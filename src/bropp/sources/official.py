"""Official repository channel (pacman)."""

from __future__ import annotations

from ..util import run


def is_available(name: str) -> bool:
    """Return whether the exact package name exists in the official repositories."""
    return run(["pacman", "-Si", name]).ok


def is_installed(name: str) -> bool:
    """pacman general: return whether a package is installed (official/foreign packages are all in the pacman DB)."""
    return run(["pacman", "-Q", name]).ok


def parse_pacman_q(stdout: str) -> str:
    """Parse the single-line output of `pacman -Q <name>` and return the version; return empty if there is no output."""
    line = stdout.strip().splitlines()[0] if stdout.strip() else ""
    if " " in line:
        return line.split(" ", 1)[1]
    return ""


def installed_version(name: str) -> str:
    """Return the version of an installed package (pacman -Q); return empty if not installed."""
    result = run(["pacman", "-Q", name])
    return parse_pacman_q(result.stdout) if result.ok else ""


def parse_pacman_search(stdout: str) -> list[dict]:
    """Parse `pacman -Ss` output, returning [{name, repo, version, description}, ...]."""
    results: list[dict] = []
    lines = stdout.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # Title line: not indented, containing "repo/name version"
        if not line.strip() or line.startswith(" ") or "/" not in line:
            i += 1
            continue
        repo, rest = line.split("/", 1)
        name, _, rest = rest.partition(" ")
        version = rest.split(" ")[0] if rest else ""
        # Description line: the next line is the description if it is indented
        desc = ""
        if i + 1 < len(lines) and lines[i + 1].strip() and lines[i + 1].startswith(" "):
            desc = lines[i + 1].strip()
            i += 1
        results.append(
            {"name": name, "repo": repo, "version": version, "description": desc}
        )
        i += 1
    return results


def search(term: str) -> list[dict]:
    """Search the official repositories by keyword."""
    result = run(["pacman", "-Ss", term])
    if not result.ok:
        return []
    return parse_pacman_search(result.stdout)
