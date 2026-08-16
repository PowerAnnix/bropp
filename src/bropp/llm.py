"""LLM abstraction layer: uniformly call OpenAI-compatible interfaces of different providers.

bropp only depends on this single thin interface: complete(system, user) -> str.
Switching provider / model / future agent backend only changes here.
"""

from __future__ import annotations

import os

import httpx

from .settings import PROVIDER_BASE_URLS  # built-in default table maintained in settings.py


class LLM:
    """One call to one LLM completion, returns text."""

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
        # client is injectable (use MockTransport in tests)
        self._client = client or httpx.Client(timeout=timeout, proxy=proxy or None)

    def _chat_raw(
        self,
        messages: list[dict],
        temperature: float | None = None,
        tools: list[dict] | None = None,
    ) -> dict:
        """Send the request and return the assistant message raw dict."""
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
        """Multi-turn conversation: messages is a [{"role", "content"}] list, returns the assistant reply text."""
        return self._chat_raw(messages, temperature).get("content") or ""

    def chat_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        temperature: float | None = None,
    ) -> tuple[str, list]:
        """Multi-turn conversation with tools, returns (content, tool_calls)."""
        msg = self._chat_raw(messages, temperature, tools=tools)
        return msg.get("content") or "", msg.get("tool_calls") or []

    def complete(self, system: str, user: str, temperature: float | None = None) -> str:
        """Send system + user two messages, returns the assistant reply text."""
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
    """Construct an LLM from the full config; returns None if [review] is not fully configured."""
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
