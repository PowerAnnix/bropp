"""npm registry 搜索：确定性候选来源（convert-npm）。"""

from __future__ import annotations

from ..net import make_client


def parse_npm_search(data: dict) -> list[dict]:
    """解析 npm search API 响应，返回 [{name, version, description, url, source}]。"""
    results: list[dict] = []
    for o in data.get("objects", []):
        pkg = o.get("package", {})
        name = pkg.get("name", "")
        if not name:
            continue
        results.append(
            {
                "name": name,
                "version": pkg.get("version", ""),
                "description": (pkg.get("description") or "").strip(),
                "url": (pkg.get("links") or {}).get("npm", "")
                or f"https://www.npmjs.com/package/{name}",
                "source": "npm",
            }
        )
    return results


def search(term: str, timeout: float | None = None) -> list[dict]:
    """按关键词搜索 npm 包；网络/协议错误抛异常（由调用方处理）。"""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://registry.npmjs.org/-/v1/search",
            params={"text": term, "size": "20"},
        )
        resp.raise_for_status()
        return parse_npm_search(resp.json())
