"""adinstall 的构建流水线：按 platform 分派到对应 pipeline。

adinstall 是执行域（下载/解包/构建/安装），与 adsearch 的只读侦察分开。
每个 platform 一个 pipeline 模块（convert_deb / convert_npm / build_source / wine），
统一产出 `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` 三件套。

统一下载前置（why）：adsearch 产出的 InstallTarget 里 `asset_url` 可能是
网络直链（如 GitHub release / VS Code 官方 API），而各 pipeline 内部都假设
`asset_url` 是**本地文件路径**（`Path(...).exists()`）。为打通「adsearch 侦察
拿到直链 → adinstall 下载并安装」的闭环，又不改动各 pipeline，在分派前统一
把网络 URL 下载到缓存、替换成本地路径。本地路径则原样透传，零开销。
"""

from __future__ import annotations

from ..models import InstallTarget, Platform
from ..render import error, phase


def detect_platform(path: str) -> Platform | None:
    """按扩展名判断本地文件的 platform；未识别返回 None。"""
    name = path.lower()
    if name.endswith(".deb"):
        return Platform.CONVERT_DEB
    if name.endswith(".tgz"):
        return Platform.CONVERT_NPM
    if name.endswith((".tar.gz", ".tar.xz", ".tar.bz2", ".zip")):
        return Platform.BUILD_SOURCE
    if name.endswith((".exe", ".msi")):
        return Platform.WINE
    if name.endswith(".appimage"):
        return Platform.APPIMAGE
    return None


def _ensure_local(target: InstallTarget) -> InstallTarget | None:
    """把 target 的 asset_url 从网络直链下载为本地文件；失败返回 None。

    本地路径（含 `file://` 之外的非 http(s) 协议）原样透传。
    下载走 fetch.download_to_cache（与 agent 共用同一套 SSRF 校验 + 大小上限 +
    代理），落在 ~/.cache/bropp/downloads/，并把 asset_url 替换为本地绝对路径。
    """
    url = target.asset_url or ""
    if not url.startswith(("http://", "https://")):
        return target

    from .. import fetch
    from ..config import load
    from ..settings import get_setting

    # adinstall 下载的是真实安装包/源码，可能很大，用 build.download_max_bytes（默认 512MB）
    # 而非 agent 侦察的 agent.download_max_bytes（默认 50MB），两者语义不同、上限分开。
    build_cfg = load().get("build") or {}
    default = get_setting("build.download_max_bytes")
    max_bytes = int(build_cfg.get("download_max_bytes", default.default if default else 536_870_912))

    phase(f"下载：{url}")
    try:
        local = fetch.download_to_cache(url, max_bytes=max_bytes)
    except fetch.DownloadError as e:
        error(f"下载失败：{e}")
        return None
    # 保留原始下载地址（供 tarball 上游更新探测 .BROPUPDATE 用），asset_url 改为本地路径
    target.source_url = target.asset_url
    target.asset_url = str(local)
    return target


def dispatch(target: InstallTarget) -> None:
    """按 target.platform 分派到对应 pipeline（含统一下载前置）。"""
    # AUR 提取的 asset_url 是包名而非下载地址，跳过下载前置
    if target.platform is not Platform.AUR_EXTRACT:
        target = _ensure_local(target)
        if target is None:
            return

    if target.platform is Platform.CONVERT_DEB:
        from . import convert_deb

        convert_deb.run_pipeline(target)
    elif target.platform is Platform.CONVERT_NPM:
        from . import convert_npm

        convert_npm.run_pipeline(target)
    elif target.platform is Platform.BUILD_SOURCE:
        from . import build_source

        build_source.run_pipeline(target)
    elif target.platform is Platform.AUR_EXTRACT:
        # AUR 提取不走 _ensure_local（asset_url 是 AUR 包名，不是下载地址）
        from . import aur_extract

        aur_extract.run_pipeline(target)
    elif target.platform is Platform.WINE:
        from . import wine

        wine.run_pipeline(target)
    elif target.platform is Platform.APPIMAGE:
        from . import appimage

        appimage.run_pipeline(target)
    else:
        error(f"暂不支持 platform：{target.platform.value}")
