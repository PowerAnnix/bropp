"""LLM 抽象层：统一调用不同提供商的 OpenAI 兼容接口。

bropp 只依赖这一个薄接口：complete(system, user) -> str。
换 provider / 换模型 / 将来换 agent 后端，都只改这里。
"""

from __future__ import annotations

import os

import httpx

# 常用提供商的 OpenAI 兼容 base_url（base_url 留空时按 provider 取默认）
PROVIDER_BASE_URLS = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "moonshot": "https://api.moonshot.cn/v1",
    "ollama": "http://localhost:11434/v1",
}


class LLM:
    """一次调用一个 LLM 补全，返回文本。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        proxy: str = "",
        timeout: float = 120,
        temperature: float = 0.0,
        max_tokens: int = 0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.proxy = proxy
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        # client 可注入（测试时用 MockTransport）
        self._client = client or httpx.Client(timeout=timeout, proxy=proxy or None)

    def _chat_raw(
        self,
        messages: list[dict],
        temperature: float | None = None,
        tools: list[dict] | None = None,
    ) -> dict:
        """发送请求，返回 assistant message 原始 dict。"""
        url = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if self.max_tokens:
            payload["max_tokens"] = self.max_tokens
        if tools:
            payload["tools"] = tools
        resp = self._client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]

    def chat(self, messages: list[dict], temperature: float | None = None) -> str:
        """多轮对话：messages 是 [{"role", "content"}] 列表，返回助手回复文本。"""
        return self._chat_raw(messages, temperature).get("content") or ""

    def chat_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        temperature: float | None = None,
    ) -> tuple[str, list]:
        """带工具的多轮对话，返回 (content, tool_calls)。"""
        msg = self._chat_raw(messages, temperature, tools=tools)
        return msg.get("content") or "", msg.get("tool_calls") or []

    def complete(self, system: str, user: str, temperature: float | None = None) -> str:
        """发送 system + user 两条消息，返回助手回复文本。"""
        return self.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
        )

    def close(self) -> None:
        self._client.close()


def llm_from_config(cfg: dict) -> LLM | None:
    """从完整配置构造 LLM；[review] 未配置完整则返回 None。"""
    review = cfg.get("review", {})
    proxy = (cfg.get("network") or {}).get("proxy", "")
    provider = review.get("provider", "")
    base_url = review.get("base_url", "") or PROVIDER_BASE_URLS.get(provider, "")
    model = review.get("model", "")
    if not base_url or not model:
        return None
    api_key_env = review.get("api_key_env", "")
    api_key = os.environ.get(api_key_env, "") if api_key_env else ""
    return LLM(
        base_url=base_url,
        model=model,
        api_key=api_key,
        proxy=proxy,
        timeout=review.get("timeout", 120.0),
        temperature=review.get("temperature", 0.0),
        max_tokens=review.get("max_tokens", 0),
    )
