"""Built-in metasearch: aggregate multiple search engine plugins, deduplicate, and rank by "officialness".

Search engines are placed as **plugins** in the `search_engines/` directory (one file = one engine,
freely add/remove); this module only handles "discover → aggregate → deduplicate → rank" and contains no
concrete engine implementation. Adding an engine does not require changing here; removing an engine only requires deleting a file.

Results are ranked by "officialness": results whose title/summary hits words like "official / official site / official download" rank first.
"""

from __future__ import annotations

from .search_engines import discover

# Officialness weighting words: hit weight (title hit ×2)
_OFFICIAL_WORDS = {
    "官方网站": 3,
    "官网下载": 3,
    "官方下载": 3,
    "官网": 2,
    "官方": 2,
    "official": 2,
}


def _dedup(results: list[dict]) -> list[dict]:
    """Deduplicate by URL (preserving first-seen order)."""
    seen: set[str] = set()
    out: list[dict] = []
    for r in results:
        if r["url"] in seen:
            continue
        seen.add(r["url"])
        out.append(r)
    return out


def _official_score(item: dict) -> int:
    """Officialness scoring: title/summary hits words like "official / official site" are weighted (title ×2)."""
    title = (item.get("title") or "").lower()
    content = (item.get("content") or "").lower()
    score = 0
    for word, weight in _OFFICIAL_WORDS.items():
        if word in title:
            score += weight * 2
        if word in content:
            score += weight
    return score


def search(
    query: str,
    engines: tuple[str, ...] | None = None,
    page: int = 1,
    timeout: float | None = None,
) -> list[dict]:
    """Aggregate multi-engine search, deduplicate, then rank by "officialness".

    When engines is None, uses **all discovered engine plugins**; a single engine failure does not affect others (silently skipped).
    """
    discovered = discover()
    if engines is None:
        names = list(discovered.keys())
    else:
        names = [n for n in engines if n in discovered]

    results: list[dict] = []
    for name in names:
        module = discovered[name]
        try:
            results.extend(module.search(query, page=page, timeout=timeout))
        except Exception:
            continue
    results = _dedup(results)
    results.sort(key=_official_score, reverse=True)
    return results
