"""PKGBUILD 内容检查：危险模式正则匹配 + source/sums 数组解析。"""

from __future__ import annotations

import re

_PATTERNS: list[tuple[str, str, str]] = [
    (r"curl\b.*\|\s*(sh|bash)", "high", "curl | sh 远程执行"),
    (r"wget\b.*\|\s*(sh|bash)", "high", "wget | sh 远程执行"),
    (r"\bbase64\b|\beval\b", "medium", "疑似混淆（base64/eval）"),
    # 只对危险目标（根/家目录）告警；`rm -rf "${pkgdir}"` 等正常清理不误报
    (r"\brm\s+-rf\s+(/\*|\/|\$HOME|~)", "high", "rm -rf 危险目标（根目录/家目录）"),
    # 写 service 文件本身是标准做法，降为 info 仅提示、不扣分
    (r"systemd|ExecStart|\.service", "info", "包含 systemd 单元/自启动，安装后请检查"),
    (r"\b(curl|wget)\b", "low", "构建时下载内容"),
]


def analyze_pkgbuild(text: str) -> list[dict]:
    findings: list[dict] = []
    for pattern, severity, msg in _PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append({"severity": severity, "message": msg})
    return findings


# 需要解析的数组字段：下载源 + 各类校验和（字段级 diff 用，见 diff 层）。
# 正则要求「行首 + 字段名 + = + (...)」，排除注释（#）与 `_source` 等变量名。
_FIELD_RE = re.compile(
    r"^\s*(?!#)(source|sha256sums|sha512sums|sha384sums|sha224sums|b2sums|md5sums|cksums)"
    r"\s*=\s*\(([^)]*)\)",
    re.MULTILINE,
)

# 数组元素：引号字符串（含内部空格/转义）或裸 token。
_TOKEN_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\S+')


def _unquote(token: str) -> str:
    """去掉首尾配对引号；双引号内处理 \\" 与 \\\\ 转义。裸 token 原样返回。"""
    if len(token) >= 2 and token[0] in ('"', "'") and token[-1] == token[0]:
        inner = token[1:-1]
        if token[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner
    return token


def parse_arrays(text: str) -> dict[str, list[str]]:
    """解析 PKGBUILD 里 source / *sums 等 bash 数组字面量，返回 {字段名: [元素...]}。

    - 只认「行首 + 字段名 + = + 单行/跨行 `(...)` 字面量数组」，元素按引号分词；
    - 保留 `${pkgver}` 等变量引用与 `文件名::URL` 重命名语法，**不做变量展开**——
      字段级 diff 要比较的是"模板"，版本升级导致的 `${pkgver}` 变化不算换源；
    - 复杂写法（变量拼接、`$(...)` 命令替换、循环生成）解析不到就返回空，
      fail-open 宁可不报也不误报。这是「必要」程度的解析，不是完整 bash 解析。
    """
    result: dict[str, list[str]] = {}
    for m in _FIELD_RE.finditer(text):
        field = m.group(1)
        body = m.group(2)
        if field in result:
            continue  # 重复定义取首个（罕见）
        result[field] = [_unquote(t) for t in _TOKEN_RE.findall(body)]
    return result


def _remote_url(s: str) -> str | None:
    """从 source 元素提取远程 URL；本地文件（patch/install/desktop 等）返回 None。"""
    if s.startswith(("http://", "https://")):
        return s
    if "::" in s:  # makepkg 重命名语法：文件名::URL
        s = s.split("::", 1)[1]
        if s.startswith(("http://", "https://")):
            return s
    return None


def _url_checksums(arrays: dict) -> list[tuple[str, str]]:
    """把 source 与 sums 按位置对齐，只保留「远程 URL 及其校验和」，返回 [(url, checksum), ...]。"""
    src = arrays.get("source", [])
    sums = (
        arrays.get("sha256sums")
        or arrays.get("b2sums")
        or arrays.get("sha512sums")
        or arrays.get("sha384sums")
        or arrays.get("sha224sums")
        or arrays.get("md5sums")
        or arrays.get("cksums")
        or []
    )
    pairs: list[tuple[str, str]] = []
    for i, s in enumerate(src):
        url = _remote_url(s)
        if url is None:
            continue
        checksum = sums[i] if i < len(sums) else ""
        pairs.append((url, checksum))
    return pairs


def diff_source_sums(old: dict, new: dict) -> list[dict]:
    """对比旧/新 source+sums 快照（parse_arrays 产出），产出确定性红旗（不靠 AI）。

    针对「换源」供应链攻击（见 README 手法②）：领养孤儿包后把 `source=`
    指向自己控制的恶意仓库、同步改 `sha256sums=`。规则：
    - 旧快照为空（首次审查，无历史可比）→ 不产出；
    - 远程 URL 集合变化 → high「换源」；
    - 远程 URL 不变但校验和变化 → high「上游内容疑似被替换」；
    - 本地 patch 等非 URL 元素增删、以及纯版本升级（${pkgver} 模板不变）不触发。
    """
    if not old:
        return []
    old_pairs = _url_checksums(old)
    new_pairs = _url_checksums(new)
    old_urls = [u for u, _ in old_pairs]
    new_urls = [u for u, _ in new_pairs]
    if old_urls != new_urls:
        return [
            {
                "severity": "high",
                "tag": "换源",
                "message": "下载源变更：source 指向的远程仓库/URL 发生变化，请核对是否仍指向可信上游",
            }
        ]
    if old_pairs != new_pairs:
        return [
            {
                "severity": "high",
                "tag": "换源",
                "message": "校验和变化但下载源未变：上游内容疑似被替换，请核对 sha256sums",
            }
        ]
    return []


# 依赖字段（供 update 的构建顺序拓扑排序）
_DEP_FIELD_RE = re.compile(
    r"^\s*(?!#)(depends|makedepends|checkdepends)\s*=\s*\(([^)]*)\)",
    re.MULTILINE,
)


def check_blocked_source(sources: list[str], blocked: list[str]) -> list[dict]:
    """检测 source 列表是否命中「已知被污染下载源」黑名单。

    用于 AUR 提取（aur-extract）场景：当用户不信任某个 AUR 仓库、想从其
    PKGBUILD 提取「官方上游 source」自己构建时，先核对 source 是否指向
    已知毒库（域名 / 仓库 URL 前缀）。命中则产出 high 红旗，调用方据此
    拒绝提取并建议改从 git / 其他途径获取，而非继续沿用被污染的 source。

    匹配规则（子串/前缀命中即算）：
    - blocked 里每一项是域名（如 "evil.example.com"）或 URL 前缀；
    - source 里任何 URL 的 host 或完整 URL 含该片段即命中。
    纯函数，便于单测；blocked 为空时直接返回空（无红旗）。
    """
    findings: list[dict] = []
    if not blocked:
        return findings
    lowered = [b.lower() for b in blocked if b]
    for src in sources:
        s = src.lower()
        for b in lowered:
            if b in s:
                findings.append(
                    {
                        "severity": "high",
                        "tag": "毒库",
                        "message": f"source 指向已知被污染下载源：{src}（命中黑名单 {b}）",
                    }
                )
                break  # 一条 source 命中一次即可，不重复报
    return findings


def parse_depends(text: str) -> list[str]:
    """解析 PKGBUILD 的 depends / makedepends / checkdepends，返回纯净包名（去版本约束、去重）。

    版本约束（`foo>=1.0`、`foo=1.0`）被剥离，只保留包名。只认「行首 + 字段 + = +
    数组」字面量；变量拼接、`$(...)` 等复杂写法解析不到就跳过（fail-open）。
    这是「必要」程度的解析，供 update 判断包间依赖顺序（外部依赖由 makepkg 自行处理）。
    """
    names: list[str] = []
    for m in _DEP_FIELD_RE.finditer(text):
        for tok in _TOKEN_RE.findall(m.group(2)):
            name = re.sub(r"[<>=].*$", "", _unquote(tok)).strip()
            if name and name not in names:
                names.append(name)
    return names
