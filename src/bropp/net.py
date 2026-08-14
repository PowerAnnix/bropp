"""网络代理：集中读取 config.toml 的代理设置，供 httpx 与子进程使用。

国内访问 GitLab / Flathub / GitHub 等常需代理；用户在 config.toml
的 [network] proxy 里配置后，bropp 的所有网络请求都走它。
"""

from __future__ import annotations

import httpx

from .config import load


def proxy_url() -> str:
    """返回代理地址；未配置则返回空字符串。"""
    network = load().get("network") or {}
    return network.get("proxy", "")


def subprocess_env() -> dict[str, str]:
    """返回带代理的子进程环境变量（git / flatpak 等外部命令用）。"""
    proxy = proxy_url()
    if not proxy:
        return {}
    return {
        "http_proxy": proxy,
        "https_proxy": proxy,
        "all_proxy": proxy,
    }


def make_client(timeout: float | None = None) -> httpx.Client:
    """构造带代理与超时配置的 httpx.Client。"""
    cfg = load()
    network = cfg.get("network") or {}
    proxy = network.get("proxy", "")
    if timeout is None:
        timeout = network.get("timeout", 15.0)
    return httpx.Client(timeout=timeout, proxy=proxy or None)
