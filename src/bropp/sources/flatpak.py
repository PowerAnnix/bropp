"""Flatpak channel.

Flatpak names are reverse domain names (e.g. com.obsproject.Studio), which differ
from Arch package names, so the "same-name replacement" determination is more
complex than for the official repositories. Here we only check whether flatpak is
available; the concrete Flatpak candidate matching is implemented in the search command.
"""

from __future__ import annotations

from ..config import load
from ..net import subprocess_env
from ..util import run


def installed() -> bool:
    """Return whether flatpak is installed and usable."""
    return run(["flatpak", "--version"]).ok


def installed_apps() -> list[str]:
    """Return the list of installed flatpak application IDs."""
    if not installed():
        return []
    result = run(["flatpak", "list", "--app", "--columns=application"])
    if not result.ok:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def app_version(appid: str) -> str:
    """Return the version of an installed flatpak application; return empty on failure."""
    result = run(["flatpak", "info", "--show-version", appid])
    return result.stdout.strip() if result.ok else ""


def parse_flatpak_search(stdout: str) -> list[dict]:
    """Parse `flatpak search --columns=application,description` output (tab-separated)."""
    results: list[dict] = []
    seen: set[str] = set()
    for line in stdout.splitlines():
        if "\t" not in line:
            continue
        appid, desc = line.split("\t", 1)
        if appid in seen:
            continue
        seen.add(appid)
        results.append({"name": appid, "version": "", "description": desc.strip()})
    return results


def search(term: str) -> list[dict]:
    """Search Flathub via flatpak."""
    if not installed():
        return []
    timeout = (load().get("network") or {}).get("timeout", 15.0)
    result = run(
        ["flatpak", "search", "--columns=application,description", term],
        timeout=timeout,
        env=subprocess_env(),
    )
    if not result.ok:
        return []
    return parse_flatpak_search(result.stdout)
