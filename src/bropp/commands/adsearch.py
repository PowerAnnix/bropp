"""adsearch command: search for software "not in Arch" and produce an install target document.

Flow:
1. Official download-source pattern library hit → fetch direct link directly via the official API;
2. Otherwise agent recon (LLM + whitelisted tools) to find the official site/direct link and determine platform;
3. Produce an "install target document" saved to the cache directory (manually editable, re-runnable).

Note: deterministic search (npm/GitHub/AUR) does not live here — within the Arch ecosystem use `bropp search`,
candidates outside the Arch ecosystem are discovered by agent recon using web_search on its own.
"""

from __future__ import annotations

import json

from ..agent import build_tools, parse_agent_output, run_agent
from ..config import load
from ..download_sources import KNOWN_SOURCES, fetch_info, match as match_known
from ..i18n import T
from ..llm import llm_from_config
from ..models import InstallTarget, Platform
from ..paths import cache_home
from ..render import detail, error, phase, warn
from ..skills import load as load_skill


def run(query: str) -> None:
    cfg = load()
    phase(T("adsearch.title", query=query))

    # Official download-source pattern library hit → get direct link directly
    known = match_known(query)
    if known:
        info = fetch_info(known)
        if info.get("asset_url"):
            detail(T("adsearch.pattern_hit", url=info["asset_url"]))
            _save_and_show(
                InstallTarget(
                    name=known.get("name", query),
                    platform=Platform(known.get("platform", "wine")),
                    upstream=known.get("upstream", ""),
                    asset_url=info.get("asset_url", ""),
                    version=info.get("version", ""),
                )
            )
            return

    # agent recon
    llm = llm_from_config(cfg)
    if llm is None:
        warn(T("adsearch.no_llm"))
        return
    target = _recon(query, llm, cfg)
    if target is None:
        error(T("adsearch.no_target"))
        return
    _save_and_show(target)


def build_recon_prompt(query: str) -> str:
    """Build the system prompt for agent recon (template from skills/adsearch_recon.md)."""
    known_text = json.dumps(KNOWN_SOURCES, ensure_ascii=False, indent=2)
    template = load_skill("adsearch_recon")
    return template.replace("{{QUERY}}", query).replace("{{KNOWN_SOURCES}}", known_text)


def _recon(query: str, llm, cfg: dict) -> InstallTarget | None:
    """Agent recon: multi-step search/fetch, produces an InstallTarget."""
    tools = build_tools()
    system = build_recon_prompt(query)
    max_steps = int((cfg.get("agent") or {}).get("max_steps", 15))
    result = run_agent(llm, system, tools, max_steps=max_steps)
    if result.aborted:
        error(T("adsearch.aborted", answer=result.answer))
        return None
    try:
        data = json.loads(result.answer)
    except json.JSONDecodeError:
        data = parse_agent_output(result.answer)
    if not isinstance(data, dict) or not data.get("name"):
        return None
    return InstallTarget.from_dict(data)


def _save_and_show(target: InstallTarget) -> None:
    """Save the install target document to cache and display it."""
    target_dir = cache_home() / "targets"
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{target.name}.json"
    path.write_text(
        json.dumps(target.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    phase(T("adsearch.target_title"))
    detail(T("adsearch.name", value=target.name))
    detail(T("adsearch.platform", value=target.platform.value))
    detail(T("adsearch.upstream", value=target.upstream or T("adsearch.undetermined")))
    detail(T("adsearch.asset_url", value=target.asset_url or T("adsearch.undetermined")))
    detail(T("adsearch.version", value=target.version or T("adsearch.undetermined")))
    detail(T("adsearch.deps", value=", ".join(target.deps_hint) if target.deps_hint else T("adsearch.none")))
    detail(T("adsearch.update_strategy", value=target.update_strategy or T("adsearch.undetermined")))
    detail(T("adsearch.saved", path=path))
    # Next-step hint: with a direct link (non-empty asset_url) can directly adinstall download+install; without one guide the user to download a local file themselves
    if target.asset_url:
        detail(T("adsearch.next_direct", name=target.name))
    else:
        detail(T("adsearch.next_manual"))
