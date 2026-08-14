"""GitHub 仓库搜索：确定性候选来源（build-source）。"""

from __future__ import annotations

from ..net import make_client


def parse_github_search(data: dict) -> list[dict]:
    """解析 GitHub search API 响应，返回 [{name, description, url, stars, source}]。"""
    results: list[dict] = []
    for it in data.get("items", []):
        results.append(
            {
                "name": it.get("full_name", ""),
                "description": (it.get("description") or "").strip(),
                "url": it.get("html_url", ""),
                "stars": it.get("stargazers_count", 0),
                "source": "github",
            }
        )
    return results


def search(term: str, timeout: float | None = None) -> list[dict]:
    """按关键词搜索 GitHub 仓库（按 stars 排序）；网络/协议错误抛异常。"""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://api.github.com/search/repositories",
            params={"q": term, "sort": "stars", "per_page": "20"},
        )
        resp.raise_for_status()
        return parse_github_search(resp.json())
