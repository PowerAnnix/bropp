"""Official download source pattern library: download API / page patterns for common software.

Provides prior knowledge for adsearch's agent reconnaissance, reducing LLM guessing:
on a match, the official API is used directly to get the direct link, more reliable than search/fetch (and can expose fake sites).

Extension: add an entry to KNOWN_SOURCES. Fields:
- upstream: official website address
- api: official download API (returns JSON containing the direct link)
- extract_field: the dotted path of the direct link in the JSON (e.g. data.downloadUrl)
- platform: build type (Platform value)
"""

from __future__ import annotations

from .net import make_client

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
}

KNOWN_SOURCES: dict[str, dict] = {
    "netease-cloud-music": {
        "name": "netease-cloud-music",
        "keywords": ["网易云", "网易云音乐", "netease", "cloudmusic", "netcloud"],
        "upstream": "https://music.163.com/",
        "api": "https://music.163.com/api/pc/package/download/latest",
        "extract_field": "data.downloadUrl",
        "version_field": "data.appVer",
        "platform": "wine",
    },
    # Add more common software here...
}


def match(query: str) -> dict | None:
    """Match the pattern library by keywords (matches keyword aliases, case-insensitive)."""
    q = query.lower()
    for val in KNOWN_SOURCES.values():
        for kw in val.get("keywords", []):
            if kw.lower() in q:
                return val
    return None


def _extract(data: dict, path: str) -> str:
    """Extract a string from JSON by a dotted path.

    Drill down layer by layer with `.get(part)`; return an empty string early if any layer is not a dict.
    `data` may become None / non-dict during the loop, so `object` is used to annotate the intermediate state.
    """
    current: object = data
    for part in path.split("."):
        if not isinstance(current, dict):
            return ""
        current = current.get(part)
    return str(current) if isinstance(current, str) else ""


def fetch_info(entry: dict, timeout: float | None = None) -> dict:
    """Call the official download API, return {"asset_url": ..., "version": ...}; return empty dict on failure."""
    api = entry.get("api", "")
    if not api:
        return {}
    try:
        with make_client(timeout=timeout) as client:
            resp = client.get(api, headers=_HEADERS, follow_redirects=True)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return {}
    return {
        "asset_url": _extract(data, entry.get("extract_field", "")),
        "version": _extract(data, entry.get("version_field", "")),
    }
