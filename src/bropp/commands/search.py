"""search command: multi-source search, returning exact package name + acquisition path.

Aggregate deterministic search across official repo / AUR / Flatpak in channel_priority order,
with the number of displayed rows controlled by ui.search_max_rows.
LLM "need → candidate" intent parsing can be layered on top later.
"""

from __future__ import annotations

from ..checks.metadata import analyze as analyze_metadata
from ..config import load
from ..rank import rank
from ..render import render_search
from ..score import compute_score_from_config
from ..sources import aur, flatpak, official


def run(query: str) -> None:
    cfg = load()
    sources = cfg.get("sources", {})
    priority = sources.get("channel_priority", ["official", "flatpak", "aur"])
    max_rows = int((cfg.get("ui") or {}).get("search_max_rows", 50))
    sort_mode = (cfg.get("ui") or {}).get("search_sort", "relevance")

    groups: dict[str, list[dict]] = {}
    errors: dict[str, str] = {}

    for channel in priority:
        if not sources.get(channel, True):
            continue
        if channel == "official":
            groups[channel] = official.search(query)
        elif channel == "flatpak":
            groups[channel] = flatpak.search(query)
        elif channel == "aur":
            try:
                items = aur.search(query)
                # Metadata-level scoring: no clone, no LLM; only votes/popularity/orphan/out-of-date/recent adoption
                for it in items:
                    it["findings"] = analyze_metadata(it)
                    it["score"] = compute_score_from_config(it["findings"], it, None, cfg)
                groups[channel] = items
            except Exception as e:
                groups[channel] = []
                errors[channel] = str(e)

    if sort_mode == "relevance":
        for channel, items in groups.items():
            groups[channel] = rank(items, query)

    render_search(groups, query, errors, max_rows=max_rows)
