"""Bing search engine plugin.

Engine plugin conventions (one file = one engine, placed in the search_engines/ directory, freely add/remove):
- ENGINE_NAME: unique engine name;
- search(query, page, timeout): start a search, return [{title, url, content, engine}, ...];
- parse(...): parse the response into a unified result (pure function, for testing).

Bing uses `format=rss` to return RSS (XML), parsed by the standard library with zero extra dependencies.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..net import make_client

ENGINE_NAME = "bing"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def parse_bing(xml_text: str) -> list[dict]:
    """Parse a Bing RSS response, return [{title, url, content, engine}]."""
    results: list[dict] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results
    for it in root.findall(".//item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        desc = (it.findtext("description") or "").strip()
        if not title or not link:
            continue
        results.append(
            {"title": title, "url": link, "content": desc, "engine": ENGINE_NAME}
        )
    return results


def search(query: str, page: int = 1, timeout: float | None = None) -> list[dict]:
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://cn.bing.com/search",
            params={"q": query, "format": "rss"},
            headers=_HEADERS,
            follow_redirects=True,
        )
        resp.raise_for_status()
        return parse_bing(resp.text)
