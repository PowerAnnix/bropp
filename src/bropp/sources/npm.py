"""npm registry search: deterministic candidate source (convert-npm)."""

from __future__ import annotations

from ..net import make_client


def parse_npm_search(data: dict) -> list[dict]:
    """Parse npm search API response, returning [{name, version, description, url, source}]."""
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
    """Search npm packages by keyword; raise on network/protocol errors (handled by the caller)."""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://registry.npmjs.org/-/v1/search",
            params={"text": term, "size": "20"},
        )
        resp.raise_for_status()
        return parse_npm_search(resp.json())
