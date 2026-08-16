"""百度千帆智能搜索插件（合法 API，需 api-key）。

引擎插件约定（单个文件 = 一个引擎，放在 search_engines/ 目录，可自由增删）：
- ENGINE_NAME：唯一引擎名；
- search(query, page, timeout)：发起搜索，返回 [{title, url, content, engine}, ...]；
- parse(...)：解析响应为统一结果（纯函数，供测试）。

相比 `baidu.py`（tn=json 非官方接口），本插件走百度千帆的**合法智能搜索 API**：
- 接口：`POST https://qianfan.baidubce.com/v2/ai_search/web_search`
- 鉴权：`Authorization: Bearer <API Key>`（从 `search.baidu_api_key_env` 指定的环境变量读）
- 免费额度：每月 1500 次

api-key 未配置时，本插件**静默返回空结果**（视为「未启用百度搜索」），
由 websearch.py 的聚合层自然跳过，不影响 bing 等其他引擎。
"""

from __future__ import annotations

import os

from ..config import load
from ..net import make_client

ENGINE_NAME = "baidu"

_ENDPOINT = "https://qianfan.baidubce.com/v2/ai_search/web_search"


def _api_key() -> str:
    """从配置的 `search.baidu_api_key_env` 环境变量名读 api-key；未配置返回空串。"""
    env_name = (load().get("search") or {}).get("baidu_api_key_env", "")
    if not env_name:
        return ""
    return os.environ.get(env_name, "")


def parse_qianfan(data: dict) -> list[dict]:
    """解析千帆智能搜索响应，返回 [{title, url, content, engine}]。

    千帆返回 `references: [{title, url, snippet, content, ...}]`，
    这里把 snippet/content 合并为 content 字段（优先 snippet，空则用 content 截断）。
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
    """调千帆智能搜索 API；无 api-key 时返回空（视为未启用）。"""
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
