"""adinstall command: install local files (unified entry) + convert non-Arch packages into pacman packages.

`-U` maps to this command: install "local files" — pacman packages (.pkg.tar.zst/.xz) passthrough `pacman -U`,
other formats (deb/npm/source/wine) go through their respective conversion pipelines. Semantics match pacman's `-U` (install local package),
bropp just additionally supports more formats.

`--from` explicitly specifies the source:
- `--from local` (default semantics): local file / directory (auto-detect platform + pacman package passthrough)
- `--from target`: read the install target document saved by adsearch
- `--from aur`: AUR extraction — extract the official upstream source from the PKGBUILD and build it yourself

The confirmation gate is inside the pipeline (after script generation, before makepkg).
"""

from __future__ import annotations

import json
from pathlib import Path

from ..build import detect_platform, dispatch
from ..execute import confirm, run_live
from ..i18n import T
from ..models import InstallTarget, Platform
from ..paths import cache_home
from ..render import detail, error, phase


def _is_pacman_pkg(path: Path) -> bool:
    """Determine whether it is a pacman package file (.pkg.tar.zst / .pkg.tar.xz).

    Judged only by the filename suffix (existence is not checked); file existence is checked separately by the caller.
    """
    return path.name.endswith((".pkg.tar.zst", ".pkg.tar.xz"))


def _install_pacman_pkg(path: Path) -> None:
    """Passthrough `pacman -U` to install a local pacman package (matching pacman's -U semantics)."""
    phase(T("adinstall.pacman_pkg", name=path.name))
    if not confirm(T("common.confirm_install")):
        detail(T("common.cancelled"))
        return
    run_live(["sudo", "pacman", "-U", "--needed", str(path)])


def _handle_local(arg: str) -> bool:
    """Handle a local file/directory: pacman packages passthrough, others go through platform dispatch. Returns whether it was handled."""
    p = Path(arg)
    if not (p.is_file() or p.is_dir()):
        return False
    if _is_pacman_pkg(p):
        _install_pacman_pkg(p)
        return True
    if p.is_dir():
        target = InstallTarget(name=p.name, platform=Platform.BUILD_SOURCE, asset_url=str(p.resolve()))
        dispatch(target)
        return True
    platform = detect_platform(arg)
    if platform is None:
        error(T("adinstall.unknown_type", arg=arg))
        return True  # Handled (with error), avoid continuing to treat it as a package name
    target = InstallTarget(name=p.stem, platform=platform, asset_url=str(p.resolve()))
    dispatch(target)
    return True


def run(arg: str, source: str = "local") -> None:
    if source == "aur":
        # AUR extraction: arg is the AUR package name
        target = InstallTarget(name=arg, platform=Platform.AUR_EXTRACT, asset_url=arg)
        dispatch(target)
        return

    # git repo URL → go straight through build-source (clone + compile)
    from ..build.build_source import is_git_url

    if is_git_url(arg):
        name = arg.rstrip("/").split("/")[-1].replace(".git", "").lower()
        target = InstallTarget(name=name, platform=Platform.BUILD_SOURCE, asset_url=arg)
        dispatch(target)
        return

    if source == "local":
        if _handle_local(arg):
            return
        error(T("adinstall.local_not_found", arg=arg))
        return

    # Default target: read the document saved by adsearch; but local files take priority (compatible with -U giving a file directly)
    if _handle_local(arg):
        return

    if "/" in arg or Path(arg).suffix:
        error(T("adinstall.file_not_found", arg=arg))
        return

    target_path = cache_home() / "targets" / f"{arg}.json"
    if not target_path.exists():
        error(T("adinstall.target_not_found", arg=arg))
        return
    try:
        target = InstallTarget.from_dict(json.loads(target_path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, KeyError):
        error(T("adinstall.target_corrupt", path=target_path))
        return
    dispatch(target)
