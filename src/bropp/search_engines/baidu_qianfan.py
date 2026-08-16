"""Baidu Qianfan intelligent search plugin (official API, requires api-key).

Engine plugin conventions (one file = one engine, placed in the search_engines/ directory, freely add/remove):
- ENGINE_NAME: unique engine name;
- search(query, page, timeout): start a search, return [{title, url, content, engine}, ...];
- parse(...): parse the response into a unified result (pure function, for testing).

Compared to `baidu.py` (tn=json unofficial interface), this plugin uses Baidu Qianfan's **official intelligent search API**:
- Interface: `POST https://qianfan.baidubce.com/v2/ai_search/web_search`
- Authentication: `Authorization: Bearer <API Key>` (read from the environment variable specified by `search.baidu_api_key_env`)
- Free quota: 1500 times per month

When api-key is not configured, this plugin **silently returns empty results** (treated as "Baidu search not enabled"),
naturally skipped by websearch.py's aggregation layer, without affecting other engines like bing.
"""

from __future__ import annotations

import os

from ..config import load
from ..net import make_client

ENGINE_NAME = "baidu"

_ENDPOINT = "https://qianfan.baidubce.com/v2/ai_search/web_search"


def _api_key() -> str:
    """Read the api-key from the environment variable name specified by config's `search.baidu_api_key_env`; returns empty string when not configured."""
    env_name = (load().get("search") or {}).get("baidu_api_key_env", "")
    if not env_name:
        return ""
    return os.environ.get(env_name, "")


def parse_qianfan(data: dict) -> list[dict]:
    """Parse a Qianfan intelligent search response, return [{title, url, content, engine}].

    Qianfan returns `references: [{title, url, snippet, content, ...}]`,
    here snippet/content are merged into the content field (prefer snippet; if empty, use content truncated).
    """
    results: list[dict] = []
    for ref in data.get("references", []):
        title = (ref.get("title") or "").strip()
        url = ref.get("url") or ""
        if not title or not url:
            continue
        content = (ref.get("snippet") or ref.get("content") or "").strip()
        results.append(
            {"title": title, "url": url, "content": content, "engine": ENGINE_NAME}
        )
    return results


def search(query: str, page: int = 1, timeout: float | None = None) -> list[dict]:
    """Call the Qianfan intelligent search API; returns empty when there is no api-key (treated as not enabled)."""
    api_key = _api_key()
    if not api_key:
        return []
    payload = {
        "messages": [{"role": "user", "content": query}],
        "search_source": "baidu_search_v2",
        "resource_type_filter": [{"type": "web", "top_k": 10}],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    with make_client(timeout=timeout) as client:
        resp = client.post(_ENDPOINT, json=payload, headers=headers)
        resp.raise_for_status()
        return parse_qianfan(resp.json())
