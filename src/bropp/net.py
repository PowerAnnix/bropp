"""Network proxy: centrally read the proxy setting from config.toml, for use by httpx and subprocesses.

Accessing GitLab / Flathub / GitHub etc. from within China often needs a proxy; once the user configures
it in config.toml's [network] proxy, all of bropp's network requests go through it.
"""

from __future__ import annotations

import httpx

from .config import load


def proxy_url() -> str:
    """Return the proxy address; return empty string when not configured."""
    network = load().get("network") or {}
    return network.get("proxy", "")


def subprocess_env() -> dict[str, str]:
    """Return subprocess environment variables with proxy (for external commands like git / flatpak)."""
    proxy = proxy_url()
    if not proxy:
        return {}
    return {
        "http_proxy": proxy,
        "https_proxy": proxy,
        "all_proxy": proxy,
    }


def make_client(timeout: float | None = None) -> httpx.Client:
    """Construct an httpx.Client with proxy and timeout config."""
    cfg = load()
    network = cfg.get("network") or {}
    proxy = network.get("proxy", "")
    if timeout is None:
        timeout = network.get("timeout", 15.0)
    return httpx.Client(timeout=timeout, proxy=proxy or None)
