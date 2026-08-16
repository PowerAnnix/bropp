"""build-source 流水线：从源码编译安装。

与 convert 不同，构建系统多样（make/cmake/meson/python/go/rust/autotools），
`.BROPBUILD` 无法机械模板生成，故用**单次 LLM**生成（非 agent 循环）：
检测构建系统（确定性）→ 列源码目录 → LLM 生成 .BROPBUILD → makepkg。

纯函数（detect_build_system / list_source / split_filename / clean_bropbuild）
无副作用、可单测；run_pipeline 是编排层。有界重试（build.max_retries）后续补。
"""

from __future__ import annotations

import re
import shutil
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

from ..config import load
from ..execute import confirm, run_live
from ..llm import llm_from_config
from ..models import PackageRecord, Source
from ..net import subprocess_env
from ..paths import BROPBUILD, BROPUPDATE, cache_home
from ..render import detail, error, phase, warn
from ..skills import load as load_skill
from ..state import StateStore
from ..util import run


def split_filename(name: str) -> tuple[str, str]:
    """从源码 tarball 文件名拆 (包名, 版本)：`foo-1.2.3.tar.gz` → ("foo", "1.2.3")。"""
    base = name
    for suf in (".tar.gz", ".tar.xz", ".tar.bz2", ".tgz", ".zip"):
        if base.endswith(suf):
            base = base[: -len(suf)]
            break
    m = re.match(r"^(.*?)[-_](\d[\w.]*)", base)
    if m:
        return m.group(1).lower(), m.group(2)
    return base.lower(), "1.0"


def detect_build_system(src_dir: Path) -> str:
    """确定性检测构建系统（按文件存在性），返回标识。"""
    markers = [
        ("CMakeLists.txt", "cmake"),
        ("meson.build", "meson"),
        ("Cargo.toml", "cargo"),
        ("go.mod", "go"),
        ("package.json", "npm"),
        ("setup.py", "python-setuptools"),
        ("pyproject.toml", "python"),
        ("configure", "autotools"),
        ("Makefile", "make"),
    ]
    for filename, sys_name in markers:
        if (src_dir / filename).exists():
            return sys_name
    return "unknown"


def list_source(src_dir: Path, limit: int = 60) -> str:
    """列出源码目录结构（递归，截断），供 LLM 生成 .BROPBUILD 参考。"""
    lines: list[str] = []
    for i, p in enumerate(sorted(src_dir.rglob("*"))):
        if i >= limit:
            lines.append("...")
            break
        rel = p.relative_to(src_dir)
        lines.append(f"{rel}/" if p.is_dir() else str(rel))
    return "\n".join(lines)


def clean_bropbuild(text: str) -> str:
    """去掉 LLM 输出里可能的 markdown 围栏，返回纯净 .BROPBUILD 文本。"""
    lines = [l for l in text.splitlines() if not l.strip().startswith("```")]
    return "\n".join(lines).strip()


def is_git_url(s: str) -> bool:
    """判断字符串是否为 git 仓库地址（启发式）。

    采用「宁可漏判、不可误判」：只有明确命中 git 特征才返回 True，否则
    fail-open 回落到现有 tarball / 本地路径处理，避免把普通 http 下载地址
    误当成 git 仓库去 clone。
    命中特征：
    - 以 git@ / ssh:// / git:// 开头（git 专属协议）
    - 以 .git 结尾
    - 知名托管平台的 owner/repo 形态（github/gitlab/bitbucket/gitee 的
      https 或 http 地址，且路径段数恰为 2，形如 host/owner/repo）
    """
    s = s.strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(("git@", "ssh://", "git://")):
        return True
    if low.endswith(".git"):
        return True
    for host in ("github.com", "gitlab.com", "bitbucket.org", "gitee.com"):
        prefix = f"https://{host}/"
        prefix_http = f"http://{host}/"
        for p in (prefix, prefix_http):
            if low.startswith(p):
                rest = s[len(p):].rstrip("/")
                # 路径段数 == 2 且无多余斜杠/参数，才是 owner/repo 形态
                if rest.count("/") == 1 and "?" not in rest:
                    return True
    return False


def parse_upstream(url: str) -> tuple[str, str, str] | None:
    """从 GitHub 的 source URL 反推 (owner/repo, 版本号, 类型)；非 GitHub 返回 None。

    这是「tarball 上游更新探测」的核心：AUR 的 -bin 包实验数据显示，绝大多数
    预编译包走 GitHub release，版本号嵌在 URL 的 tag 段。能从 URL 解析出
    owner/repo + 版本号，就能用 `git ls-remote --tags` 查最新版（确定性、不烧 LLM）。

    支持三种形态（实验数据归纳）：
    - release 资产：`github.com/<owner>/<repo>/releases/download/<tag>/<asset>`
      → ("<owner>/<repo>", "<tag>", "release")
    - 源码归档：`github.com/<owner>/<repo>/archive/<tag>.tar.gz`
      → ("<owner>/<repo>", "<tag>", "archive")
    - tag 归档：`github.com/<owner>/<repo>/archive/refs/tags/<tag>.tar.gz`
      → ("<owner>/<repo>", "<tag>", "archive")

    版本号保留原样（含 v 前缀，如 v1.2.3），比较时由调用方统一去 v 前缀。
    解析失败 / 非 GitHub URL 返回 None（调用方据此跳过自动更新）。
    """
    import re

    s = url.strip()
    # 两种形态分开匹配，便于准确取版本号（archive 的版本在文件名里，带压缩后缀）
    m_release = re.match(
        r"https?://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/",
        s,
    )
    if m_release:
        return m_release.group(1), m_release.group(2), "release"

    m_archive = re.match(
        r"https?://github\.com/([^/]+/[^/]+)/archive/(?:refs/tags/)?([^/]+)",
        s,
    )
    if m_archive:
        version = re.sub(r"\.(tar\.gz|tar\.xz|tar\.bz2|tgz|zip)$", "", m_archive.group(2))
        return m_archive.group(1), version, "archive"

    return None


def fetch_source(url: str, dest: Path, *, depth: int = 1) -> tuple[bool, str]:
    """拉取 git 仓库到 dest，优先增量 pull，失败退回全量 clone。

    与 clone_source 的区别：dest 已是 git 仓库时走 `git pull --ff-only` 增量
    （只拉 diff，快、省流量），复用本地缓存；pull 失败（上游 force-push 导致
    非 fast-forward、仓库损坏）则删除后 `git clone` 兜底。首次（dest 不存在）
    直接 clone。

    走 net.subprocess_env() 注入代理；depth 控制浅克隆深度（默认 1）。
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    # 已有仓库 → 增量 pull
    if dest.exists() and (dest / ".git").exists():
        pull = run(
            ["git", "-C", str(dest), "pull", "--ff-only"],
            timeout=600,
            env=subprocess_env(),
        )
        if pull.ok:
            return True, ""
        # pull 失败（force-push / 损坏）→ 删除后走 clone 兜底
        shutil.rmtree(dest)
    result = run(
        ["git", "clone", "--depth", str(depth), url, str(dest)],
        timeout=600,
        env=subprocess_env(),
    )
    if result.ok:
        return True, ""
    return False, (result.stderr or result.stdout or "未知错误").strip()


def clone_source(url: str, dest: Path, *, depth: int = 1) -> tuple[bool, str]:
    """浅克隆 git 仓库到 dest（首次安装用；更新请用 fetch_source 走增量 pull）。"""
    return fetch_source(url, dest, depth=depth)


def git_version(src_dir: Path) -> str:
    """从 git 仓库取一个可用作 pkgver 的版本串。

    回退链：`git describe --tags --always` → `git rev-parse --short HEAD`
    → 固定 "1.0"。浅克隆（--depth 1）可能拿不到 tag，故必须容忍回退；
    版本号仅作展示与状态库记录，不影响构建本身。
    """
    for cmd in (
        ["git", "describe", "--tags", "--always"],
        ["git", "rev-parse", "--short", "HEAD"],
    ):
        result = run(cmd, cwd=str(src_dir), timeout=30)
        out = result.stdout.strip()
        if result.ok and out:
            return out
    return "1.0"


def git_head_short(src_dir: Path) -> str:
    """取 git 仓库当前 HEAD 的短哈希（7 位），供 .BROPUPDATE 做「是否有新版」对比。

    与 git_version 不同：这里固定用 commit 短哈希（而非 tag），因为 .BROPUPDATE
    里用 `git ls-remote HEAD` 拿到的也是 commit 哈希，两者才能直接比较。
    取不到（非 git 目录 / 无提交）返回空串。
    """
    result = run(["git", "rev-parse", "--short", "HEAD"], cwd=str(src_dir), timeout=30)
    if result.ok:
        return result.stdout.strip()
    return ""


def render_bropupdate_git(repo_url: str, current_head: str) -> str:
    """生成 git 上游包的 .BROPUPDATE 脚本内容（幂等，纯函数便于测试）。

    脚本逻辑：`git ls-remote` 探测上游最新 commit 短哈希 → 与安装时的
    current_head 对比 → 无更新则直接退出（幂等）；有更新则委托 bropp
    重新走 build-source（`bropp adinstall <repo_url>`，会重新 clone + 构建）。
    """
    return (
        "#!/bin/bash\n"
        "# bropp 生成的 git 上游更新脚本（幂等）：有新版才重建\n"
        f'REPO_URL="{repo_url}"\n'
        f'CURRENT="{current_head}"\n'
        'LATEST=$(git ls-remote "$REPO_URL" HEAD 2>/dev/null | cut -c1-12)\n'
        'if [ -z "$LATEST" ]; then\n'
        '    echo "无法探测上游最新版本，跳过"\n'
        '    exit 0\n'
        'fi\n'
        'if [ "$LATEST" = "$CURRENT" ]; then\n'
        '    echo "已是最新（$CURRENT）"\n'
        '    exit 0\n'
        'fi\n'
        'echo "发现新版本：$CURRENT → $LATEST，重新构建"\n'
        'exec bropp adinstall "$REPO_URL"\n'
    )


def render_bropupdate_tarball(owner_repo: str, current_version: str, source_url: str) -> str:
    """生成 GitHub release tarball 包的 .BROPUPDATE 脚本内容（幂等，纯函数便于测试）。

    脚本逻辑：`git ls-remote --tags` 拿上游所有 tag → 去 v 前缀 + 版本排序
    （bash `sort -V`）取最新 → 与安装时的 current_version 对比 → 无更新则
    幂等退出；有更新则 `bropp adinstall <source_url>` 重新下载构建。

    版本排序用 bash `sort -V`（对 vX.Y.Z 主流版本号足够；极端版本号可能有偏差，
    属「必要」程度的简化，与 vercmp 的定位一致）。
    """
    return (
        "#!/bin/bash\n"
        "# bropp 生成的 GitHub tarball 更新脚本（幂等）：有新版才重建\n"
        f'OWNER_REPO="{owner_repo}"\n'
        f'CURRENT="{current_version}"\n'
        f'SOURCE_URL="{source_url}"\n'
        'LATEST=$(git ls-remote --tags "https://github.com/$OWNER_REPO" 2>/dev/null \\\n'
        "    | sed 's#.*refs/tags/##; s/\\^{}//' \\\n"
        "    | sed 's/^v//' \\\n"
        "    | grep -E '^[0-9]' \\\n"
        '    | sort -V | tail -1)\n'
        'if [ -z "$LATEST" ]; then\n'
        '    echo "无法探测上游最新版本，跳过"\n'
        '    exit 0\n'
        'fi\n'
        'if [ "$LATEST" = "$CURRENT" ]; then\n'
        '    echo "已是最新（$CURRENT）"\n'
        '    exit 0\n'
        'fi\n'
        'echo "发现新版本：$CURRENT → $LATEST，重新构建"\n'
        'exec bropp adinstall "$SOURCE_URL"\n'
    )


def _extract_source(asset: str, dest: Path) -> Path | None:
    """把源码（tarball / zip）解包到 dest，返回解包出的源码目录；失败返回 None。"""
    p = Path(asset)
    if tarfile.is_tarfile(p):
        with tarfile.open(p) as tf:
            tf.extractall(dest, filter="data")
    elif zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as zf:
            zf.extractall(dest)
    else:
        return None
    # 找到顶层目录（解包后通常只有一个 foo-1.2.3/ 目录）
    entries = [e for e in dest.iterdir() if e.is_dir()]
    if len(entries) == 1:
        return entries[0]
    return dest


def _llm_generate_bropbuild(llm, *, name, version, build_sys, listing, source_mode="tarball", source_name="", last_error="") -> str:
    """单次 LLM 生成 .BROPBUILD（无工具、无循环）；指令模板来自 skills/build_bropbuild.md。

    source_mode 区分两种来源，决定 .BROPBUILD 的 source/构建方式：
    - "tarball"：源码是压缩包，source=("<tarball 文件名>")、build() 里解包编译；
    - "dir"：源码已是一整个目录（git clone / 本地目录），source=() 留空、
      build()/package() 直接对 workdir 里的源码目录操作。
    """
    system = load_skill("build_bropbuild")
    user = (
        f"目标包名：{name}，版本：{version}\n"
        f"检测到的构建系统：{build_sys}\n"
        f"源码来源模式：{source_mode}\n"
        f"源码文件名/目录名：{source_name}\n\n"
        f"源码目录结构：\n{listing}\n"
    )
    if source_mode == "dir":
        user += (
            "\n注意：源码已就位于构建目录下（目录名见「源码文件名/目录名」），"
            "不要写 source=() 之外的下载/解包逻辑，build() 直接 cd 进该目录编译即可。\n"
        )
    if last_error:
        user += f"\n上一次构建失败的错误信息：\n{last_error}\n请修正 .BROPBUILD 后重新输出。"
    return clean_bropbuild(llm.complete(system, user))


def _acquire_source(target, cfg: dict):
    """获取源码到 workdir，返回 (name, version, build_sys, listing, source_mode, source_name) 或 None。

    三种来源（按 asset_url 判定）：
    1. 本地目录 → 检测后整体拷到 workdir/<dirname>；
    2. git URL → 浅克隆到 workdir/<repo_name>，版本号用 git 推导；
    3. 本地压缩包（tarball/zip）→ 拷贝 tarball 到 workdir，解包检测（build 时 makepkg 再解）。

    包名 name 先从来源推导（tarball 拆文件名 / git 取仓库名 / 目录取目录名），
    据此建 workdir = cache_home()/name，再落盘 + 检测。返回 None 表示失败（已打印 error）。
    """
    raw = target.asset_url or ""

    # 先定 name（不落盘也能推）与版本初值
    if Path(raw).is_dir():
        name = Path(raw).name.lower()
    elif is_git_url(raw):
        name = raw.rstrip("/").split("/")[-1].replace(".git", "").lower()
    else:
        asset = Path(raw)
        if not asset.is_file():
            error(f"源码不存在：{asset}")
            return None
        name, _ = split_filename(asset.name)

    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)

    # 1. 本地目录
    if Path(raw).is_dir():
        src_dir = Path(raw)
        build_sys = detect_build_system(src_dir)
        listing = list_source(src_dir)
        version = target.version or "1.0"
        # 目录整体拷到 workdir 下（makepkg 的 startdir）
        shutil.copytree(src_dir, workdir / src_dir.name, dirs_exist_ok=True)
        return name, version, build_sys, listing, "dir", src_dir.name

    # 2. git 仓库
    if is_git_url(raw):
        git_depth = int((cfg.get("build") or {}).get("git_depth", 1))
        clone_dir = workdir / name
        ok, err = fetch_source(raw, clone_dir, depth=git_depth)
        if not ok:
            error(f"git 拉取失败：{err[:300]}")
            return None
        build_sys = detect_build_system(clone_dir)
        listing = list_source(clone_dir)
        version = target.version or git_version(clone_dir)
        return name, version, build_sys, listing, "dir", name

    # 3. 本地压缩包：拷贝 tarball 到 workdir（makepkg 的 source 在 startdir 找），
    #    再解包检测（检测用临时目录，不影响 workdir 里的原 tarball）
    asset = Path(raw)
    shutil.copy2(asset, workdir / asset.name)
    with tempfile.TemporaryDirectory() as tmp:
        src_dir = _extract_source(str(asset), Path(tmp))
        if src_dir is None:
            error("无法解包源码（仅支持 tar.gz/tar.xz/tar.bz2/zip）")
            return None
        build_sys = detect_build_system(src_dir)
        listing = list_source(src_dir)
    version = target.version or split_filename(asset.name)[1]
    return name, version, build_sys, listing, "tarball", asset.name


def run_pipeline(target) -> None:
    """build-source 流水线：获取源码 → 检测构建系统 → LLM 生成 .BROPBUILD → 确认 → makepkg → 记状态库。"""
    cfg = load()

    llm = llm_from_config(cfg)
    if llm is None:
        error("build-source 依赖 LLM 生成构建脚本，请先配置 [review] provider/model/api_key_env")
        return

    acquired = _acquire_source(target, cfg)
    if acquired is None:
        return
    name, version, build_sys, listing, source_mode, source_name = acquired

    phase(f"编译源码：{name}")
    detail(f"构建系统：{build_sys} · 包名 {name} · 版本 {version}")

    # workdir 已在 _acquire_source 里就位并落好源码（git clone / 目录拷入 / tarball 拷贝）
    workdir = cache_home() / name

    # 有界重试：生成 .BROPBUILD → 装依赖 → 构建（捕获错误）→ 失败喂错误重试
    max_retries = int((cfg.get("build") or {}).get("max_retries", 3))
    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    last_error = ""
    built = False
    for attempt in range(max_retries + 1):
        try:
            bropbuild = _llm_generate_bropbuild(
                llm, name=name, version=version, build_sys=build_sys,
                listing=listing, source_mode=source_mode, source_name=source_name,
                last_error=last_error,
            )
        except Exception as e:
            error(f"LLM 生成构建脚本失败：{e}")
            return
        (workdir / BROPBUILD).write_text(bropbuild, encoding="utf-8")
        run_live(["makepkg", "-p", BROPBUILD, "-s"], cwd=workdir, timeout=build_timeout)
        result = run(["makepkg", "-p", BROPBUILD, "-Cf"], cwd=workdir, timeout=int(build_timeout))
        if result.ok:
            built = True
            break
        last_error = (result.stderr or result.stdout or "")[-2000:]
        if attempt < max_retries:
            warn(f"构建失败，第 {attempt + 1}/{max_retries} 次重试：{last_error.strip()[:120]}")
    if not built:
        error(f"构建重试 {max_retries} 次仍未成功，请查看构建脚本：{workdir / BROPBUILD}")
        return

    # 展示 + 确认闸门
    warn("该包由 LLM 生成的构建脚本编译，未做内容审查，安装存在风险，请自行确认来源可信")
    detail(f"构建脚本：{workdir / BROPBUILD}")

    if not confirm("确认安装？"):
        warn("已取消")
        return

    rc = run_live(["makepkg", "-p", BROPBUILD, "-i"], cwd=workdir, timeout=build_timeout)
    if rc != 0:
        error(f"makepkg 安装失败（返回码 {rc}）")
        return

    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.BUILT,
            version=version,
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    phase(f"已安装 {name}")
    detail("已写入状态库")

    # 6. git 上游：生成 .BROPUPDATE（幂等更新脚本，供 update 命令执行）
    raw = target.asset_url or ""
    if is_git_url(raw):
        clone_dir = workdir / name
        head = git_head_short(clone_dir)
        if head:
            (workdir / BROPUPDATE).write_text(
                render_bropupdate_git(raw, head), encoding="utf-8"
            )
            detail(f"已生成更新脚本：{workdir / BROPUPDATE}")
        else:
            warn("无法取 git HEAD，跳过生成 .BROPUPDATE")

    # 7. GitHub release tarball：能解析出 owner/repo 则生成 .BROPUPDATE
    #    （原始下载地址存在 target.source_url，由 _ensure_local 下载前保留）
    if source_mode == "tarball":
        src_url = target.source_url or raw
        parsed = parse_upstream(src_url)
        if parsed:
            owner_repo, ver, _kind = parsed
            (workdir / BROPUPDATE).write_text(
                render_bropupdate_tarball(owner_repo, ver, src_url), encoding="utf-8"
            )
            detail(f"已生成更新脚本：{workdir / BROPUPDATE}")
