"""集中配置 schema：所有可配置项的单一事实来源。

每个 Setting 含默认值、类型、说明、档位（normal/advanced/danger）。
config.py 据此生成默认配置、校验、生成示例配置。
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass

TIER_NORMAL = "normal"
TIER_ADVANCED = "advanced"
TIER_DANGER = "danger"

# pacman 风格 flag → 子命令 的默认映射（危险项：改坏会导致命令错乱）
# 原则：pacman/paru 里这么用，bropp 里也必须这么用（语义一致）；bropp 特有
# 功能的映射以「不破坏原语义」为前提。`-U` 装本地文件（pacman 包透传，其余走
# adinstall 转换）、`-Scc` 清缓存。
DEFAULT_FLAG_MAP = {
    "-Syu": "update",
    "-Suy": "update",
    "-Ss": "search",
    "-S": "install",
    "-Rs": "remove",
    "-R": "remove",
    "-Qm": "inventory",
    "-Qi": "status",
    "-Q": "status",
    "-U": "adinstall",
    "-Sc": "clean",
    "-Scc": "clean",
}

# 常用 LLM provider 的 OpenAI 兼容 base_url（`review.base_url` 留空时按 provider 取默认）。
# 集中放 settings.py（而非散在 llm.py），与「一切可配置的单一事实来源」一致；
# 用户仍可用 `review.base_url` 覆盖任一 provider 的地址。
PROVIDER_BASE_URLS = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "moonshot": "https://api.moonshot.cn/v1",
    "ollama": "http://localhost:11434/v1",
}


@dataclass(frozen=True)
class Setting:
    key: str
    default: object
    type: str
    help: str
    tier: str = TIER_NORMAL


SETTINGS: list[Setting] = [
    # ── 顶层：语言 / 确认（打开配置最先看到、最常用）──
    Setting("language", "zh", "str", "报告语言：zh / en"),
    Setting("confirm", True, "bool", "是否每次执行前人工确认"),
    # ── 网络（国内用户几乎必改：AUR / LLM / GitHub 都要代理）──
    Setting("network.proxy", "", "str", "网络代理，如 http://127.0.0.1:7890；留空不启用"),
    Setting("network.timeout", 15.0, "float", "通用网络超时（秒），用于 AUR/Flatpak 等"),
    # ── LLM（AI 审查核心，必配 provider/model/key 三项在前）──
    Setting("review.provider", "", "str", "LLM provider：deepseek/openai/groq/moonshot/ollama"),
    Setting("review.model", "", "str", "模型名，如 deepseek-chat"),
    Setting("review.api_key_env", "", "str", "从哪个环境变量读 API key"),
    Setting("review.base_url", "", "str", "OpenAI 兼容接口地址；留空按 provider 取默认", TIER_ADVANCED),
    Setting("review.timeout", 120.0, "float", "LLM 请求超时（秒）"),
    Setting("review.temperature", 0.0, "float", "LLM 生成温度（审查建议低）", TIER_ADVANCED),
    Setting("review.max_tokens", 0, "int", "LLM 最大生成 token 数；0 = 不限制", TIER_ADVANCED),
    # ── 渠道（启用/禁用源 + 优先级）──
    Setting("sources.official", True, "bool", "启用官方仓库渠道"),
    Setting("sources.flatpak", True, "bool", "启用 Flatpak 渠道"),
    Setting("sources.aur", True, "bool", "启用 AUR 渠道"),
    Setting(
        "sources.channel_priority",
        ["official", "flatpak", "aur"],
        "list",
        "渠道优先级（决定 search 的搜索顺序）",
        TIER_ADVANCED,
    ),
    Setting(
        "sources.blocked_sources",
        [],
        "list",
        "已知被污染的下载源（域名 / 仓库 URL 前缀）黑名单；AUR 提取时若 source 命中则拒绝并建议改从 git/其他途径获取",
        TIER_DANGER,
    ),
    # ── 显示偏好（轻量、常用）──
    Setting("ui.search_max_rows", 50, "int", "搜索每渠道最多显示条数"),
    Setting(
        "ui.search_sort",
        "relevance",
        "str",
        "搜索排序：relevance=相关度排序，alphabetical=字母序",
    ),
    # ── 搜索（内嵌元搜索的引擎配置）──
    Setting(
        "search.baidu_api_key_env",
        "",
        "str",
        "百度千帆智能搜索的 api-key 环境变量名（留空则默认不启用百度搜索，仅剩 bing）",
        TIER_NORMAL,
    ),
    # ── 评分阈值（进阶）──
    Setting(
        "score.recommend_min",
        75,
        "int",
        "综合评分 ≥ 此值建议「推荐」",
        TIER_ADVANCED,
    ),
    Setting(
        "score.caution_min",
        45,
        "int",
        "综合评分 ≥ 此值「谨慎」，低于此值「不建议」",
        TIER_ADVANCED,
    ),
    # ── 构建（adinstall，进阶、冷门）──
    Setting("build.max_retries", 3, "int", "构建失败有界重试次数（adinstall）"),
    Setting("build.aur_git_base", "https://aur.archlinux.org", "str", "AUR git 仓库地址（可换镜像）", TIER_ADVANCED),
    Setting("build.timeout", 1800.0, "float", "构建超时（秒）", TIER_ADVANCED),
    Setting(
        "build.git_depth",
        1,
        "int",
        "build-source 从 git 仓库拉源码时的浅克隆深度（--depth；1=只取最新，省时省盘，一般够用）",
        TIER_ADVANCED,
    ),
    Setting(
        "build.download_max_bytes",
        536_870_912,  # 512MB：源码/二进制安装包常较大，adinstall 下载上限单独放宽
        "int",
        "adinstall 下载安装包的最大字节数（默认 512MB；agent 侦察的下载另见 agent.download_max_bytes）",
        TIER_ADVANCED,
    ),
    # ── wine（Windows 应用经 wine 安装）──
    Setting(
        "wine.dpi_scale",
        96,
        "int",
        "wine prefix 的 DPI 缩放（96=100%% 144=150%% 192=200%%）。默认 96：部分应用（如网易云）默认不开启高 DPI，直接设高会错位，建议先 96 在软件内开高 DPI 后再调 192",
        TIER_NORMAL,
    ),
    Setting(
        "wine.arch",
        "win64",
        "str",
        "wine prefix 架构：win64 / win32",
        TIER_ADVANCED,
    ),
    Setting(
        "wine.timeout",
        600,
        "int",
        "wine 静默安装超时（秒）",
        TIER_ADVANCED,
    ),
    Setting(
        "appimage.dir",
        "~/.local/bin",
        "str",
        "AppImage 安装目录（单文件可执行，默认放 PATH 里的 ~/.local/bin）",
        TIER_ADVANCED,
    ),
    # ── agent 侦察（进阶 + 危险）──
    Setting("agent.max_steps", 8, "int", "有界 agent 的最大步数", TIER_ADVANCED),
    Setting("agent.fetch_max_bytes", 500_000, "int", "web_fetch 单次最大读取字节数（防超大页面拖垮内存）", TIER_ADVANCED),
    Setting("agent.download_max_bytes", 50_000_000, "int", "download 单次最大下载字节数（防撑爆磁盘）", TIER_ADVANCED),
    Setting(
        "agent.allow_private_urls",
        False,
        "bool",
        "是否允许 agent 访问内网/本机地址（默认禁止，防 SSRF）",
        TIER_DANGER,
    ),
    # ── flag 映射（最危险，沉底）──
    Setting(
        "cli.flag_map",
        DEFAULT_FLAG_MAP,
        "dict",
        "pacman 风格 flag → 子命令映射（改坏会导致命令错乱）",
        TIER_DANGER,
    ),
]


def defaults() -> dict:
    """由 schema 生成嵌套默认配置（深拷贝，避免共享可变对象）。"""
    cfg: dict = {}
    for s in SETTINGS:
        node = cfg
        parts = s.key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = copy.deepcopy(s.default)
    return cfg


def get_setting(key: str) -> Setting | None:
    """按点分路径查 Setting。"""
    for s in SETTINGS:
        if s.key == key:
            return s
    return None


def _toml_value(v: object) -> str:
    """把 Python 值转成 TOML 字面量。"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return (
            "{ "
            + ", ".join(f"{json.dumps(k, ensure_ascii=False)} = {_toml_value(x)}" for k, x in v.items())
            + " }"
        )
    return str(v)


def _emit(lines: list[str], node: dict, prefix: str) -> None:
    for key, value in node.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            s = get_setting(full)
            # 区分「分组」与「dict 值」：自身是 type=dict 的 Setting（如 cli.flag_map）
            # 应内联输出 `key = { ... }`，而不是展开成 [cli.flag_map] 子段。
            if s is not None and s.type == "dict":
                lines.append(f"# {s.help}（档位：{s.tier}）")
                lines.append(f"{key} = {_toml_value(value)}")
                lines.append("")
                continue
            if s:
                lines.append(f"# {s.help}（档位：{s.tier}）")
            # 顶层分组前加分组标题，便于导航（裸顶层键 language/confirm 不在此分支）
            if not prefix:
                title = GROUP_TITLES.get(key)
                if title:
                    lines.append(f"# ── {title} ──")
            lines.append(f"[{full}]")
            _emit(lines, value, full)
        else:
            s = get_setting(full)
            if s:
                lines.append(f"# {s.help}（档位：{s.tier}）")
            lines.append(f"{key} = {_toml_value(value)}")
            lines.append("")


# 顶层分组的中文标题（按展示顺序，配合 SETTINGS 的排序让 `config --dump`
# 按「常用 → 进阶 → 危险」分区，帮助用户快速定位要改的项）。
# key 为点分路径的第一段；group 注释只对「裸顶层键」生效（language/confirm），
# 其余分组标题由下方 GROUP_TITLES 标注在 [section] 前。
GROUP_TITLES: dict[str, str] = {
    "network": "网络（国内访问 AUR / LLM / GitHub 通常需配代理）",
    "review": "LLM 审查引擎（AI 审查的核心配置）",
    "sources": "渠道开关（启用 / 禁用各来源）",
    "ui": "显示偏好",
    "search": "内嵌搜索（元搜索引擎）",
    "score": "AUR 综合评分阈值",
    "build": "构建 / adinstall",
    "wine": "wine（Windows 应用）",
    "appimage": "AppImage（单文件可执行）",
    "agent": "有界 agent 侦察",
    "cli": "pacman flag 映射（危险）",
}


def sample_toml() -> str:
    """生成带注释的示例配置（含每项说明与档位 + 分组标题）。"""
    lines = [
        "# bropp 配置示例（`bropp config --dump` 生成，可复制到 ~/.config/bropp/config.toml）",
        "# 档位：normal=常规，advanced=高级，danger=危险（改前请三思）",
        "# 排列顺序：常用 → 进阶 → 危险，便于快速找到要改的项",
        "",
    ]
    _emit(lines, defaults(), "")
    return "\n".join(lines)
