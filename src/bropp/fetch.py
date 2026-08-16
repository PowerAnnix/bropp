"""Unified download: download a network URL to the local cache, shared by agent reconnaissance and adinstall download.

Design intent (why):
- The download action is scattered across the agent's whitelisted tools and adinstall's "asset_url → local file",
  and the security requirements (SSRF public-network validation + size limit + proxy) must be consistent, otherwise
  an inconsistency of "agent downloads are restricted but adinstall downloads are bypassed" would arise. Hence a single entry point.
- The return value is `Path` (the caller receives "the downloaded local file" result), not text for the LLM.
  The agent layer wraps it with a text description itself (see agent._download).

Security boundaries:
- SSRF validation: http/https only; all IPs resolved from the host must be public, otherwise reject;
  allow on resolution failure (fail-open), see check_public_url's comment for the trade-off.
- Size limit: abort and delete the partial file when exceeded, to avoid filling the disk / leaving bad data.
- Write target limited to the cache directory (`~/.cache/bropp/`); out-of-bounds rejected.
"""

from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse

from .config import load
from .i18n import T
from .net import make_client
from .paths import cache_home


class DownloadError(Exception):
    """Unified exception for download failure (invalid URL / SSRF rejected / out-of-bounds / limit exceeded / network error)."""


def _is_private_ip(ip_str: str) -> bool:
    """Determine whether an IP is a non-public address (private / loopback / link-local / reserved); pure function for easy testing."""
    return not ipaddress.ip_address(ip_str).is_global


def check_public_url(url: str) -> str | None:
    """Validate that a URL only points to a public address; returns None if valid, otherwise an error message.

    Anti-SSRF: the download target URL may be provided by the LLM (agent reconnaissance), and may be induced to access
    the local machine (127.0.0.1 / ::1), the internal network (10/8, 172.16/12, 192.168/16),
    cloud metadata addresses (169.254.169.254), etc. Rules:
    - http/https only;
    - if any IP resolved from the hostname is non-public (is_global=False), reject;
    - localhost / *.localhost / *.local are rejected directly.

    Allow on resolution failure (rather than reject): real SSRF targets (internal IP literals,
    localhost, cloud metadata IPs) do not depend on DNS resolution and can be blocked here; whereas public domains
    under a proxy environment ([network] proxy) often fail or get poisoned on local direct resolution, and fail-closed
    would wrongly break normal downloads. After allowing through, the downstream httpx (via proxy) decides success/failure.
    Known residual risk: DNS rebinding (inconsistent re-resolution between lookup and connection) is a TOCTOU,
    and can only be fully solved by pinning the IP at the connection layer — not fixed in the short term, so do not treat this validation as absolute security.
    """
    try:
        p = urlparse(url)
    except ValueError:
        return T("fetch.invalid_url")
    if p.scheme not in ("http", "https"):
        return T("fetch.only_http")
    host = p.hostname
    if not host:
        return T("fetch.missing_host")
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return T("fetch.local_forbidden")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return None
    for info in infos:
        # info[4] is the sockaddr tuple (IPv4: (ip, port); IPv6: (ip, port, flowinfo, scopeid)),
        # the first element is the address string. Explicit str() removes the type-inference ambiguity (str | int).
        addr = str(info[4][0])
        # IPv6 link-local addresses may carry a %scope (e.g. fe80::1%eth0), which ipaddress doesn't accept, so strip it
        addr = addr.split("%", 1)[0]
        if _is_private_ip(addr):
            return T("fetch.private_forbidden")
    return None


def _safe_target(dest: str) -> Path | None:
    """Resolve a relative path inside the cache directory to an absolute path; returns None when out of bounds (prevents path-traversal writes)."""
    base = cache_home().resolve()
    target = (base / dest).resolve() if dest else base
    if not str(target).startswith(str(base) + "/") and target != base:
        return None
    return target


def download_to_cache(
    url: str,
    dest: str = "",
    *,
    allow_private: bool | None = None,
    max_bytes: int | None = None,
) -> Path:
    """Download `url` to the cache directory and return the local file path.

    Arguments:
    - url: download address (http/https only).
    - dest: relative path inside the cache directory; when empty it falls into the `downloads/` subdirectory with the URL's filename.
    - allow_private: whether to allow internal addresses; when None (default) reads config's agent.allow_private_urls.
    - max_bytes: maximum bytes; when None (default) reads config's agent.download_max_bytes.

    Raises DownloadError (carrying a human-readable message) rather than returning an error code, and the caller decides
    whether to abort / degrade based on it. On success it guarantees the file is fully written (the partial file is deleted when the limit is exceeded).
    """
    url = url.strip()
    if not url:
        raise DownloadError(T("fetch.missing_url"))

    # Safe defaults: when max_bytes is not explicitly given, take it from config's agent.download_max_bytes;
    # when allow_private is not explicitly given, take it from config's agent.allow_private_urls (default deny).
    # Use settings.get_setting().default as a fallback to avoid hardcoding magic numbers in code.
    from .settings import get_setting

    cfg = load()
    agent_cfg = cfg.get("agent") or {}
    if max_bytes is None:
        default = get_setting("agent.download_max_bytes")
        max_bytes = int(agent_cfg.get("download_max_bytes", default.default if default else 50_000_000))
    if allow_private is None:
        allow_private = bool(agent_cfg.get("allow_private_urls", False))

    if not allow_private:
        err = check_public_url(url)
        if err:
            raise DownloadError(err)

    target = _safe_target(dest)
    if target is None:
        raise DownloadError(T("fetch.path_outside_cache"))
    if not dest:
        # by default fall into the downloads/ subdirectory, to avoid mixing with package directories (~/.cache/bropp/<name>/)
        name = Path(urlparse(url).path).name or "download"
        target = target / "downloads" / name

    try:
        with make_client() as client:
            with client.stream("GET", url, follow_redirects=True) as resp:
                resp.raise_for_status()
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with open(target, "wb") as f:
                    for chunk in resp.iter_bytes():
                        written += len(chunk)
                        if written > max_bytes:
                            f.close()
                            target.unlink(missing_ok=True)
                            raise DownloadError(
                                T("fetch.exceeded", max_bytes=max_bytes)
                            )
                        f.write(chunk)
    except DownloadError:
        raise
    except Exception as e:
        raise DownloadError(T("fetch.failed", e=e)) from e

    return target
