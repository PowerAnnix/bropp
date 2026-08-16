"""adinstall's build pipeline: dispatch to the corresponding pipeline by platform.

adinstall is the execution domain (download/unpack/build/install), kept separate
from adsearch's read-only reconnaissance. Each platform has one pipeline module
(convert_deb / convert_npm / build_source / wine), all of which produce the
`.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` trio.

Unified download pre-step (why): in the InstallTarget produced by adsearch,
`asset_url` may be a direct network link (e.g. GitHub release / VS Code official
API), while each pipeline internally assumes `asset_url` is a **local file path**
(`Path(...).exists()`). To close the loop of "adsearch reconnaissance obtains a
direct link → adinstall downloads and installs" without modifying any pipeline,
network URLs are downloaded to the cache and replaced with a local path before
dispatch. Local paths are passed through unchanged with zero overhead.
"""

from __future__ import annotations

from ..i18n import T
from ..models import InstallTarget, Platform
from ..render import error, phase


def detect_platform(path: str) -> Platform | None:
    """Determine the platform of a local file by extension; return None if unrecognized."""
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
    """Download the target's asset_url (if a direct network link) to a local file; return None on failure.

    Local paths (including non-http(s) protocols other than `file://`) are passed
    through unchanged. Downloading goes through fetch.download_to_cache (sharing
    the same SSRF validation + size cap + proxy as the agent), lands in
    ~/.cache/bropp/downloads/, and replaces asset_url with the local absolute path.
    """
    url = target.asset_url or ""
    if not url.startswith(("http://", "https://")):
        return target

    from .. import fetch
    from ..config import load
    from ..settings import get_setting

    # adinstall downloads real installer packages/source, which may be large, so use
    # build.download_max_bytes (default 512MB) rather than the agent reconnaissance's
    # agent.download_max_bytes (default 50MB); the two have different semantics and separate caps.
    build_cfg = load().get("build") or {}
    default = get_setting("build.download_max_bytes")
    max_bytes = int(build_cfg.get("download_max_bytes", default.default if default else 536_870_912))

    phase(T("build.downloading", url=url))
    try:
        local = fetch.download_to_cache(url, max_bytes=max_bytes)
    except fetch.DownloadError as e:
        error(T("build.download_failed", e=e))
        return None
    # Keep the original download URL (used for tarball upstream update detection via
    # .BROPUPDATE), and switch asset_url to the local path.
    target.source_url = target.asset_url
    target.asset_url = str(local)
    return target


def dispatch(target: InstallTarget) -> None:
    """Dispatch to the corresponding pipeline by target.platform (including the unified download pre-step)."""
    # AUR extraction's asset_url is a package name rather than a download URL, so skip the download pre-step.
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
        # AUR extraction does not go through _ensure_local (asset_url is an AUR package name, not a download URL).
        from . import aur_extract

        aur_extract.run_pipeline(target)
    elif target.platform is Platform.WINE:
        from . import wine

        wine.run_pipeline(target)
    elif target.platform is Platform.APPIMAGE:
        from . import appimage

        appimage.run_pipeline(target)
    else:
        error(T("build.unsupported_platform", platform=target.platform.value))
