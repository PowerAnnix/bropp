"""必应搜索引擎插件。

引擎插件约定（单个文件 = 一个引擎，放在 search_engines/ 目录，可自由增删）：
- ENGINE_NAME：唯一引擎名；
- search(query, page, timeout)：发起搜索，返回 [{title, url, content, engine}, ...]；
- parse(...)：解析响应为统一结果（纯函数，供测试）。

必应用 `format=rss` 返回 RSS（XML），标准库解析，零额外依赖。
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
    """解析必应 RSS 响应，返回 [{title, url, content, engine}]。"""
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
