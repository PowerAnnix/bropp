"""AUR channel: identify foreign packages (pacman -Qm).

AUR is one of pacman's "foreign package" sources, but pacman only knows they are
foreign packages, not where they specifically come from — this is exactly the
provenance information bropp fills in.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..net import make_client
from ..util import run


def parse_qm(stdout: str) -> list[tuple[str, str]]:
    """Parse `pacman -Qm` output, returning [(name, version), ...]."""
    packages: list[tuple[str, str]] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        name, version = line.split(" ", 1)
        packages.append((name, version))
    return packages


def foreign_packages() -> list[tuple[str, str]]:
    """List all foreign (AUR / manually installed) packages."""
    result = run(["pacman", "-Qm"])
    if not result.ok:
        return []
    return parse_qm(result.stdout)


def parse_aur_search(data: dict) -> list[dict]:
    """Parse AUR RPC search results, returning a candidate list with a unified structure."""
    results: list[dict] = []
    for r in data.get("results", []):
        results.append(
            {
                "name": r["Name"],
                "version": r.get("Version", ""),
                "description": r.get("Description") or "",
                "votes": r.get("NumVotes", 0),
                "popularity": r.get("Popularity", 0.0),
                "maintainer": r.get("Maintainer"),
                "out_of_date": r.get("OutOfDate") is not None,
                "first_submitted": r.get("FirstSubmitted"),
                "last_modified": r.get("LastModified"),
            }
        )
    return results


def search(term: str, timeout: float | None = None) -> list[dict]:
    """Search AUR RPC by keyword; network/protocol errors raise an exception (the caller distinguishes failure from no results)."""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://aur.archlinux.org/rpc/",
            params={"v": "5", "type": "search", "arg": term},
        )
        resp.raise_for_status()
        return parse_aur_search(resp.json())


def parse_aur_info(data: dict) -> dict | None:
    """Parse AUR RPC info result; return None if there is no result."""
    results = data.get("results", [])
    if not results:
        return None
    r = results[0]
    return {
        "name": r["Name"],
        "version": r.get("Version", ""),
        "description": r.get("Description") or "",
        "votes": r.get("NumVotes", 0),
        "popularity": r.get("Popularity", 0.0),
        "maintainer": r.get("Maintainer"),
        "out_of_date": r.get("OutOfDate") is not None,
        "package_base": r.get("PackageBase"),
        "url": r.get("URL"),
        "first_submitted": r.get("FirstSubmitted"),
        "last_modified": r.get("LastModified"),
    }


def info(name: str, timeout: float | None = None) -> dict | None:
    """Query a specific AUR package precisely; return None if it does not exist, raise on network/protocol errors."""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://aur.archlinux.org/rpc/",
            params={"v": "5", "type": "info", "arg[]": name},
        )
        resp.raise_for_status()
        return parse_aur_info(resp.json())


def parse_aur_info_batch(data: dict) -> dict[str, dict]:
    """Parse batch info results, returning {name: info}."""
    result: dict[str, dict] = {}
    for r in data.get("results", []):
        info = parse_aur_info({"results": [r]})
        if info:
            result[info["name"]] = info
    return result


def info_batch(names: list[str], timeout: float | None = None) -> dict[str, dict]:
    """Batch-query AUR packages precisely, returning {name: info}; raise on network/protocol errors."""
    if not names:
        return {}
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://aur.archlinux.org/rpc/",
            params={"v": "5", "type": "info", "arg[]": names},
        )
        resp.raise_for_status()
        return parse_aur_info_batch(resp.json())


def fetch_repo(
    name: str,
    git_base: str,
    dest: Path,
    env: dict[str, str] | None = None,
) -> tuple[bool, str]:
    """Fetch the AUR package repository into dest, preferring incremental update. Return (success, brief failure description).

    - dest is already a git repo → `git pull --ff-only` incremental update, reusing the local cache;
    - otherwise (first time / pull failed, e.g. upstream force-push caused a non-fast-forward or the repo is corrupted)
      → delete and fall back to a full `git clone`.

    Incremental updates not only save time, bandwidth, and AUR hits; `--ff-only` fails
    on a force-push and degrades to clone, naturally getting the latest state after the
    force-push (rather than spinning in place on the old history).
    env passes subprocess environment variables (e.g. proxy); the caller uses the returned brief failure description for hints.
    """
    if dest.exists() and (dest / ".git").exists():
        pull = run(["git", "-C", str(dest), "pull", "--ff-only"], env=env)
        if pull.ok:
            return True, ""
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    clone = run(["git", "clone", f"{git_base}/{name}.git", str(dest)], env=env)
    if clone.ok:
        return True, ""
    return False, clone.stderr.strip()[:200]
