"""内嵌元搜索：用 httpx 直连搜索引擎，不依赖外部二进制。

借鉴 searxng-go 的机制（引擎适配器 = 构造请求 + 解析响应）：
- 百度用 `tn=json` 返回 JSON；
- 必应用 `format=rss` 返回 RSS（XML，标准库解析）；
两者都无需 HTML 解析，保持零新增依赖（仅 httpx + 标准库）。

结果按「官方度」加权排序：标题/摘要命中「官方/官网/官方下载」等词的结果靠前。
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from .net import make_client

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 官方度加权词：命中权重（标题命中 ×2）
_OFFICIAL_WORDS = {
    "官方网站": 3,
    "官网下载": 3,
    "官方下载": 3,
    "官网": 2,
    "官方": 2,
    "official": 2,
}


def parse_baidu(data: dict) -> list[dict]:
    """解析百度 tn=json 响应，返回 [{title, url, content, engine}]。"""
    results: list[dict] = []
    for e in data.get("feed", {}).get("entry", []):
        title = (e.get("title") or "").strip()
        url = e.get("url") or ""
        if not title or not url:
            continue
        results.append(
            {
                "title": title,
                "url": url,
                "content": (e.get("abs") or "").strip(),
                "engine": "baidu",
            }
        )
    return results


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
            {"title": title, "url": link, "content": desc, "engine": "bing"}
        )
    return results


def _search_baidu(query: str, page: int = 1, timeout: float | None = None) -> list[dict]:
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://www.baidu.com/s",
            params={"wd": query, "rn": "10", "tn": "json", "pn": str((page - 1) * 10)},
            headers=_HEADERS,
            follow_redirects=True,
        )
        resp.raise_for_status()
        return parse_baidu(resp.json())


def _search_bing(query: str, page: int = 1, timeout: float | None = None) -> list[dict]:
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://cn.bing.com/search",
            params={"q": query, "format": "rss"},
            headers=_HEADERS,
            follow_redirects=True,
        )
        resp.raise_for_status()
        return parse_bing(resp.text)


# 引擎注册表：name -> search(query, page, timeout) -> list[dict]
_ENGINES = {"baidu": _search_baidu, "bing": _search_bing}


def _dedup(results: list[dict]) -> list[dict]:
    """按 URL 去重（保留首次出现顺序）。"""
    seen: set[str] = set()
    out: list[dict] = []
    for r in results:
        if r["url"] in seen:
            continue
        seen.add(r["url"])
        out.append(r)
    return out


def _official_score(item: dict) -> int:
    """官方度打分：标题/摘要命中「官方/官网」等词加权（标题 ×2）。"""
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
    engines: tuple[str, ...] = ("baidu", "bing"),
    page: int = 1,
    timeout: float | None = None,
) -> list[dict]:
    """聚合多引擎搜索，去重后按「官方度」加权排序。

    单个引擎失败不影响其他引擎（静默跳过）。
    """
    results: list[dict] = []
    for name in engines:
        fn = _ENGINES.get(name)
        if fn is None:
            continue
        try:
            results.extend(fn(query, page=page, timeout=timeout))
        except Exception:
            continue
    results = _dedup(results)
    results.sort(key=_official_score, reverse=True)
    return results
