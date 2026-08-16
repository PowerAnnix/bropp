"""内嵌元搜索：聚合多个搜索引擎插件，去重后按「官方度」加权排序。

搜索引擎以**插件**形式放在 `search_engines/` 目录（单个文件 = 一个引擎，
可自由增删），本模块只负责「发现 → 聚合 → 去重 → 排序」，不含任何具体
引擎实现。新增引擎无需改这里，删引擎也只需删文件。

结果按「官方度」加权排序：标题/摘要命中「官方/官网/官方下载」等词的结果靠前。
"""

from __future__ import annotations

from .search_engines import discover

# 官方度加权词：命中权重（标题命中 ×2）
_OFFICIAL_WORDS = {
    "官方网站": 3,
    "官网下载": 3,
    "官方下载": 3,
    "官网": 2,
    "官方": 2,
    "official": 2,
}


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
    engines: tuple[str, ...] | None = None,
    page: int = 1,
    timeout: float | None = None,
) -> list[dict]:
    """聚合多引擎搜索，去重后按「官方度」加权排序。

    engines 为 None 时使用**全部已发现的引擎插件**；单个引擎失败不影响其他（静默跳过）。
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
