"""install command: install an exact package from the specified source.

Channel decision lives in decide.py; the AUR path goes
"clone → deterministic checks → AI review → report → confirm → makepkg",
and writes the conclusion to the state store (for update to compare source_hash).
"""

from __future__ import annotations

import hashlib
import time

from ..checks import run_all as run_checks
from ..checks.pkgbuild import parse_arrays
from ..config import load
from ..decide import decide
from ..execute import confirm, maybe_view_pkgbuild, run_live
from ..models import PackageRecord, Source, Suggestion, review_entry
from ..net import subprocess_env
from ..paths import cache_home
from ..i18n import T
from ..render import detail, error, phase, render_install_report, warn
from ..review.direct import DirectReviewer
from ..score import compute_score_from_config
from ..sources import aur, flatpak, official
from ..state import StateStore


def run(name: str, source: str | None = None, dry_run: bool = False) -> None:
    try:
        channel = decide(name, explicit=source)
    except Exception as e:
        error(T("install.resolve_failed", e=e))
        return
    if channel is None:
        error(T("install.not_found", name=name))
        return
    if channel is Source.OFFICIAL:
        _official(name, dry_run)
    elif channel is Source.FLATPAK:
        _flatpak(name, dry_run)
    elif channel is Source.AUR:
        _aur(name, dry_run)


def _official(name: str, dry_run: bool) -> None:
    phase(T("install.official", name=name))
    detail(T("common.will_run", cmd=f"sudo pacman -S {name}"))
    if dry_run:
        detail(T("common.dry_run_note"))
        return
    if not confirm(T("common.continue_install")):
        warn(T("common.cancelled"))
        return
    run_live(["sudo", "pacman", "-S", name])
    StateStore().upsert(
        PackageRecord(name=name, source=Source.OFFICIAL, version=official.installed_version(name))
    )


def _flatpak(appid: str, dry_run: bool) -> None:
    phase(T("install.flatpak", name=appid))
    detail(T("common.will_run", cmd=f"flatpak install -y {appid}"))
    if dry_run:
        detail(T("common.dry_run_note"))
        return
    if not confirm(T("common.continue_install")):
        warn(T("common.cancelled"))
        return
    run_live(["flatpak", "install", "-y", appid])
    StateStore().upsert(
        PackageRecord(name=appid, source=Source.FLATPAK, version=flatpak.app_version(appid))
    )


def _find_pkgfile(repo) -> object:
    """Find the package file produced by makepkg (.pkg.tar.zst / .pkg.tar.xz) in the build directory.

    Returns a Path or None. makepkg output looks like `<name>-<version>-<arch>.pkg.tar.zst`.
    """
    from pathlib import Path

    matches = sorted(Path(repo).glob("*.pkg.tar.*"))
    return matches[0] if matches else None


def _aur(name: str, dry_run: bool) -> None:
    cfg = load()
    try:
        info = aur.info(name)
    except Exception as e:
        error(T("install.aur_query_failed", e=e))
        return
    if info is None:
        error(T("install.aur_not_found", name=name))
        return

    git_base = (cfg.get("build") or {}).get("aur_git_base", "https://aur.archlinux.org")
    repo = cache_home() / name
    ok, err = aur.fetch_repo(name, git_base, repo, env=subprocess_env())
    if not ok:
        error(T("install.fetch_failed", e=err))
        return

    pkgbuild_path = repo / "PKGBUILD"
    if not pkgbuild_path.exists():
        error(T("install.no_pkgbuild"))
        return
    pkgbuild_text = pkgbuild_path.read_text(encoding="utf-8")

    findings = run_checks(repo, info, pkgbuild_text)
    reviewer = DirectReviewer.from_config()
    review = reviewer.review(name=name, content=pkgbuild_text)
    score = compute_score_from_config(findings, info, review, cfg)

    render_install_report(name, info, findings, review, score)

    if dry_run:
        detail(T("common.dry_run_note"))
        return

    if score.suggestion is Suggestion.AVOID:
        warn(T("install.avoid_risk", score=score.score))
        detail(T("install.avoid_hint"))
        detail(T("install.pkgbuild_path", path=pkgbuild_path))

    # Give the user a chance to review the PKGBUILD source line by line (matching paru's safety behavior)
    maybe_view_pkgbuild(pkgbuild_path)

    if not confirm(T("common.confirm_install")):
        warn(T("common.cancelled"))
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    # Split into three phases: install deps (sudo) → build (fakeroot, no root) → install (sudo),
    # the build phase has no root prompt at all (matching the paru experience).
    if run_live(["makepkg", "-s"], cwd=repo, timeout=build_timeout) != 0:
        error(T("install.deps_failed"))
        return
    if run_live(["makepkg", "-f"], cwd=repo, timeout=build_timeout) != 0:
        error(T("install.build_failed"))
        return
    # Locate the build artifact (*.pkg.tar.zst / *.pkg.tar.xz) and install it with pacman -U
    pkgfile = _find_pkgfile(repo)
    if pkgfile is None:
        error(T("install.no_artifact"))
        return
    run_live(["sudo", "pacman", "-U", "--needed", str(pkgfile)], timeout=build_timeout)

    source_hash = hashlib.sha256(pkgbuild_text.encode("utf-8")).hexdigest()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    store = StateStore()
    # Reinstall scenario: keep existing review history and append this conclusion (instead of overwriting and losing history)
    existing = store.get(name)
    history = list(existing.review_history) if existing else []
    history.append(review_entry(now, review.verdict, score.score, review.summary))
    store.upsert(
        PackageRecord(
            name=name,
            source=Source.AUR,
            version=info.get("version", ""),
            verdict=review.verdict,
            source_hash=source_hash,
            source_snapshot=parse_arrays(pkgbuild_text),
            last_reviewed_at=now,
            notes=review.summary,
            score=score.score,
            suggestion=score.suggestion,
            review_history=history,
        )
    )
    phase(T("install.done", name=name))
    detail(T("install.state_saved"))
