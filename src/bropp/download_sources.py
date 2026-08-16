"""官方下载源模式库：常见软件的官方下载 API / 页面模式。

给 adsearch 的 agent 侦察提供先验知识，减少 LLM 瞎猜：
命中时直接用官方 API 拿直链，比搜索/抓取更可靠（且能识破山寨站）。

扩展：往 KNOWN_SOURCES 加条目即可。字段：
- upstream：官网地址
- api：官方下载 API（返回 JSON，含直链）
- extract_field：直链在 JSON 里的点分路径（如 data.downloadUrl）
- platform：构建类型（Platform 值）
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
    # 更多常见软件往这里加……
}


def match(query: str) -> dict | None:
    """按关键词匹配模式库（匹配 keywords 别名，大小写不敏感）。"""
    q = query.lower()
    for val in KNOWN_SOURCES.values():
        for kw in val.get("keywords", []):
            if kw.lower() in q:
                return val
    return None


def _extract(data: dict, path: str) -> str:
    """按点分路径从 JSON 提取字符串。

    逐层 `.get(part)` 下钻；任何一层不是 dict 就提前返回空串。
    `data` 在循环中可能变成 None / 非 dict，故用 `object` 标注中间态。
    """
    current: object = data
    for part in path.split("."):
        if not isinstance(current, dict):
            return ""
        current = current.get(part)
    return str(current) if isinstance(current, str) else ""


def fetch_info(entry: dict, timeout: float | None = None) -> dict:
    """调用官方下载 API，返回 {"asset_url": ..., "version": ...}；失败返回空 dict。"""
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
