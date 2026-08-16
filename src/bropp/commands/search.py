"""search 命令：多源搜索，返回确切包名 + 获取途径。

按 channel_priority 顺序聚合官方仓库 / AUR / Flatpak 的确定性搜索，
显示条数由 ui.search_max_rows 控制。
后续可在其上叠加 LLM 的"需求 → 候选"意图解析。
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
                # 元数据层评分：不 clone、不跑 LLM，仅 votes/热度/孤儿/过时/新近领养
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
