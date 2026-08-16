"""update command: official pacman -Syu + AUR review update + bropp self-built package update.

- Official packages: passthrough `sudo pacman -Syu`.
- AUR packages: iterate the state store → batch-query current versions → compare against recorded versions → only for
  those with updates `fetch_repo` (git pull incremental, reuse cache) → compute source_hash → compare against the record,
  only run checks + AI review when it has changed.
- converted/built/wine packages: run the .BROPUPDATE script in cache (reserved, see _update_managed).
"""

from __future__ import annotations

import hashlib
import time

from ..checks import run_all as run_checks
from ..checks.pkgbuild import diff_source_sums, parse_arrays, parse_depends
from ..config import load
from ..deps import build_order
from ..execute import confirm, maybe_view_pkgbuild, run_live
from ..models import Source, review_entry
from ..net import subprocess_env
from ..paths import BROPUPDATE, cache_home
from ..i18n import T
from ..render import detail, error, phase, render_update_summary, warn
from ..review.direct import DirectReviewer
from ..score import compute_score_from_config
from ..sources import aur, flatpak
from ..state import StateStore
from ..version import vercmp


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def find_outdated(records: list, infos: dict) -> list[tuple]:
    """Find AUR packages with a new version available: [(record, info), ...].

    Versions are compared using Arch semantics (vercmp), not string `!=` — `1.0-10` vs `1.0-9`,
    epoch / pkgrel differences all correctly identify "genuinely has an update".
    """
    outdated = []
    for r in records:
        if r.source != Source.AUR:
            continue
        cur = infos.get(r.name)
        if cur and cur.get("version") and vercmp(cur["version"], r.version) > 0:
            outdated.append((r, cur))
    return outdated


def run(dry_run: bool = False) -> None:
    """update command: official pacman -Syu → Flatpak update → AUR review update → self-built package .BROPUPDATE.

    Each phase is independent and non-interrupting (an empty/failed phase does not affect subsequent phases).
    """
    cfg = load()
    store = StateStore()

    # 1. Official system upgrade (pacman has its own [Y/n] confirmation)
    phase(T("update.official"))
    if dry_run:
        detail(T("common.will_run", cmd="sudo pacman -Syu"))
    else:
        run_live(["sudo", "pacman", "-Syu"])

    # 2. Flatpak update (flatpak has its own confirmation; skipped if no flatpak or no apps installed)
    if flatpak.installed() and flatpak.installed_apps():
        phase(T("update.flatpak"))
        if dry_run:
            detail(T("common.will_run", cmd="flatpak update"))
        else:
            run_live(["flatpak", "update"])

    # 3. AUR update
    _update_aur(cfg, store, dry_run)

    # 4. bropp self-built package (converted/built/wine) update: run the .BROPUPDATE script
    _update_managed(store, dry_run)


def _update_aur(cfg: dict, store: StateStore, dry_run: bool) -> None:
    """Review update for AUR packages: batch-query versions → only review changed ones → build + install."""
    phase(T("update.check_aur"))
    aur_records = [r for r in store.list_all() if r.source == Source.AUR]
    if not aur_records:
        detail(T("update.no_aur"))
        return

    try:
        infos = aur.info_batch([r.name for r in aur_records])
    except Exception as e:
        error(T("update.aur_query_failed", e=e))
        return

    outdated = find_outdated(aur_records, infos)
    if not outdated:
        detail(T("update.all_latest"))
        return

    detail(T("update.found", n=len(outdated)))

    git_base = (cfg.get("build") or {}).get("aur_git_base", "https://aur.archlinux.org")
    reviewed: list[dict] = []
    deps_map: dict[str, list[str]] = {}
    for r, cur in outdated:
        repo = cache_home() / r.name
        ok, err = aur.fetch_repo(r.name, git_base, repo, env=subprocess_env())
        if not ok:
            warn(T("update.fetch_skip", name=r.name, e=err))
            continue
        pkgbuild = repo / "PKGBUILD"
        if not pkgbuild.exists():
            warn(T("update.no_pkgbuild_skip", name=r.name))
            continue
        text = pkgbuild.read_text(encoding="utf-8")
        deps_map[r.name] = parse_depends(text)
        new_hash = _hash(text)
        if new_hash == r.source_hash:
            reviewed.append(
                {"record": r, "info": cur, "hash": new_hash, "review": None, "findings": [], "score": None}
            )
        else:
            snapshot = parse_arrays(text)
            # Field-level diff: source change / checksum change are deterministic red flags (not AI-dependent)
            diff_findings = diff_source_sums(r.source_snapshot, snapshot)
            findings = run_checks(repo, cur, text) + diff_findings
            r.source_snapshot = snapshot
            diff_text = "\n".join(f["message"] for f in diff_findings)
            review = DirectReviewer.from_config().review(name=r.name, content=text, diff=diff_text)
            score = compute_score_from_config(findings, cur, review, cfg)
            r.review_history.append(
                review_entry(time.strftime("%Y-%m-%d %H:%M:%S"), review.verdict, score.score, review.summary)
            )
            reviewed.append(
                {"record": r, "info": cur, "hash": new_hash, "review": review, "findings": findings, "score": score}
            )

    render_update_summary(reviewed)

    if dry_run:
        detail(T("common.dry_run_note"))
        return

    if not confirm(T("update.confirm")):
        warn(T("common.cancelled"))
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    # Build in dependency topological order: depended-upon packages before those depending on them (A depends on B → build B first)
    order = build_order(deps_map)
    by_name = {item["record"].name: item for item in reviewed}

    # Phase one: build one by one (install deps sudo → makepkg fakeroot no root), collect artifacts
    built_pkgs: list = []
    for name in order:
        item = by_name.get(name)
        if item is None:
            continue
        r = item["record"]
        repo = cache_home() / r.name
        detail(T("update.build", name=r.name))
        # For packages whose PKGBUILD changed (needs re-review), give the user a chance to review the source
        if item["review"] is not None:
            maybe_view_pkgbuild(repo / "PKGBUILD")
        if run_live(["makepkg", "-s"], cwd=repo, timeout=build_timeout) != 0:
            error(T("update.deps_fail_skip", name=r.name))
            continue
        if run_live(["makepkg", "-f"], cwd=repo, timeout=build_timeout) != 0:
            error(T("update.build_fail_skip", name=r.name))
            continue
        from ..commands.install import _find_pkgfile

        pkgfile = _find_pkgfile(repo)
        if pkgfile is None:
            error(T("update.no_artifact_skip", name=r.name))
            continue
        built_pkgs.append((r, item, pkgfile))

    # Phase two: unified pacman -U install (sudo once), then update the state store
    if built_pkgs:
        if confirm(T("update.confirm_install_n", n=len(built_pkgs))):
            run_live(
                ["sudo", "pacman", "-U", "--needed"] + [str(p) for _, _, p in built_pkgs],
                timeout=build_timeout,
            )
        for r, item, _pkg in built_pkgs:
            r.version = item["info"]["version"]
            r.source_hash = item["hash"]
            if item["review"] is not None:
                r.verdict = item["review"].verdict
                r.notes = item["review"].summary
            if item["score"] is not None:
                r.score = item["score"].score
                r.suggestion = item["score"].suggestion
            r.last_reviewed_at = time.strftime("%Y-%m-%d %H:%M:%S")
            store.upsert(r)

    phase(T("update.done"))


def _update_managed(store: StateStore, dry_run: bool) -> None:
    """Update entry point for converted/built/wine packages — runs the `.BROPUPDATE` script.

    These packages are not tracked by pacman / AUR and have no standard git repo to pull, so updates rely on the
    `~/.cache/bropp/<name>/.BROPUPDATE` (alongside .BROREMOVE) that adinstall generates for each package.
    The "is there a new version" decision is handled idempotently by the script itself; bropp only runs it when present.

    Current state: only git-upstream built packages (build-source compiles from a git repo) generate
    `.BROPUPDATE` (see build/build_source.py); converted / wine packages are not auto-updated
    (99% are user-provided installers, updated manually via `adinstall <new file>`).
    """
    managed = [
        r for r in store.list_all()
        if r.source in (Source.CONVERTED, Source.BUILT, Source.WINE)
    ]
    if not managed:
        return
    phase(T("update.managed"))
    for r in managed:
        script = cache_home() / r.name / BROPUPDATE
        if not script.exists():
            detail(T("update.managed_skip", name=r.name, script=BROPUPDATE))
            continue
        detail(T("update.managed_run", script=script))
        if dry_run or not confirm(T("update.managed_confirm", name=r.name)):
            continue
        run_live(["bash", str(script)])
