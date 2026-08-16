"""aur-extract pipeline: after an AUR source is compromised, extract the official upstream source from PKGBUILD and build it yourself.

Positioning (a survival strategy, not normal installation): when the user suspects or
has confirmed that an AUR repository is compromised (malicious PKGBUILD / poisoned
source) but the upstream official source is still trustworthy, take this path:
- inherit only the objectively verifiable parts of PKGBUILD — "source + sha256sums + depends";
- hand the potentially poisoned "build() / package()" logic to the LLM to rewrite cleanly;
- produce the .BROP* trio, managing the build yourself from then on and completely
  detaching from the AUR repository that may remain compromised.

Key guardrails:
- before extraction, use check_blocked_source to verify whether the source matches the
  "known poisoned repo" blacklist; if it matches, reject directly and suggest getting it
  from git / other channels instead;
- inheriting source+sums means the guardrail is powerless when source points to a poisoned
  source, so after generation the upstream URL must be prominently displayed for the user
  to verify; the manual confirmation gate cannot be omitted.

The pure function (extract_source_sums) is unit-testable; run_pipeline is the orchestration layer.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..checks.pkgbuild import check_blocked_source, parse_arrays, parse_depends
from ..config import load
from ..execute import confirm, run_live
from ..i18n import T
from ..llm import llm_from_config
from ..models import PackageRecord, Source
from ..paths import BROPBUILD, cache_home
from ..render import detail, error, phase, warn
from ..skills import load as load_skill
from ..sources import aur
from ..state import StateStore
from ..util import run


def extract_source_sums(pkgbuild_text: str) -> tuple[list[str], list[str]]:
    """Extract the (source, sums) arrays from PKGBUILD.

    Reuse checks.pkgbuild.parse_arrays (only recognizes the line-leading `source=(...)` literal);
    sums are taken by priority sha256sums → b2sums → ... → cksums.
    Return empty lists when nothing can be extracted (callers degrade the prompt based on this).
    """
    arrays = parse_arrays(pkgbuild_text)
    sources = arrays.get("source", [])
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
    return sources, sums


def _llm_generate_bropbuild(llm, *, name, pkgbuild_text, depends) -> str:
    """Single LLM call to translate PKGBUILD into .BROPBUILD (reusing source/sums, rewriting the build logic)."""
    system = load_skill("aur_extract")
    user = (
        f"目标包名：{name}\n"
        f"依赖清单（已解析）：{' '.join(depends) if depends else '（无）'}\n\n"
        f"原始 PKGBUILD 内容（仅作参考，source/sums/depends 照抄，build/package 重写）：\n"
        f"{pkgbuild_text}\n"
    )
    from .build_source import clean_bropbuild

    return clean_bropbuild(llm.complete(system, user))


def run_pipeline(target) -> None:
    """aur-extract full pipeline: fetch PKGBUILD → poisoned repo detection → LLM translates .BROPBUILD → confirm → makepkg → record to state store."""
    cfg = load()
    name = target.name or ""
    if not name:
        error(T("extract.missing_name"))
        return

    llm = llm_from_config(cfg)
    if llm is None:
        error(T("extract.llm_required"))
        return

    # 1. Fetch the AUR PKGBUILD (read-only, incremental)
    git_base = (cfg.get("build") or {}).get("aur_git_base", "https://aur.archlinux.org")
    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)
    repo_dir = workdir / "_aur"
    ok, err = aur.fetch_repo(name, git_base, repo_dir)
    if not ok:
        error(T("extract.fetch_failed", name=name, e=err or T("extract.unknown_error")))
        return
    pkgbuild_path = repo_dir / "PKGBUILD"
    if not pkgbuild_path.exists():
        error(T("extract.empty_repo", name=name))
        return
    pkgbuild_text = pkgbuild_path.read_text(encoding="utf-8", errors="replace")

    # 2. Extract source/sums + dependencies
    sources, sums = extract_source_sums(pkgbuild_text)
    depends = parse_depends(pkgbuild_text)
    if not sources:
        error(T("extract.no_source"))
        return

    # 3. Poisoned repo blacklist detection
    blocked = (cfg.get("sources") or {}).get("blocked_sources", [])
    blocked_findings = check_blocked_source(sources, blocked)
    if blocked_findings:
        for f in blocked_findings:
            error(f["message"])
        warn(T("extract.blocked"))
        return

    # 4. LLM translates .BROPBUILD
    phase(T("extract.title", name=name))
    detail(T("extract.upstream", sources="、".join(sources)))
    detail(T("extract.sums_deps", sums=len(sums), deps=len(depends)))
    try:
        bropbuild = _llm_generate_bropbuild(llm, name=name, pkgbuild_text=pkgbuild_text, depends=depends)
    except Exception as e:
        error(T("extract.llm_failed", e=e))
        return
    (workdir / BROPBUILD).write_text(bropbuild, encoding="utf-8")

    # 5. Display upstream + risk reminder + confirm gate
    warn(T("extract.reuse_warn"))
    detail(T("convert.build_script", path=workdir / BROPBUILD))
    warn(T("extract.detach_warn"))

    if not confirm(T("extract.confirm")):
        warn(T("common.cancelled"))
        return

    # 6. makepkg build + install
    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    rc = run_live(["makepkg", "-p", BROPBUILD, "-si"], cwd=workdir, timeout=build_timeout)
    if rc != 0:
        error(T("convert.makepkg_failed", rc=rc))
        return

    # 7. Record to state store (source=built, note marks it as coming from aur-extract)
    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.BUILT,
            version=target.version or "",
            notes=T("extract.notes"),
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    phase(T("install.done", name=name))
    detail(T("extract.done_note"))
