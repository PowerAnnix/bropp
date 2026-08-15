"""官方仓库渠道（pacman）。"""

from __future__ import annotations

from ..util import run


def is_available(name: str) -> bool:
    """判断确切包名是否存在于官方仓库。"""
    return run(["pacman", "-Si", name]).ok


def is_installed(name: str) -> bool:
    """pacman 通用：判断包是否已安装（官方/外来包都在 pacman DB）。"""
    return run(["pacman", "-Q", name]).ok


def parse_pacman_q(stdout: str) -> str:
    """解析 `pacman -Q <name>` 的单行输出，返回版本；无输出返回空。"""
    line = stdout.strip().splitlines()[0] if stdout.strip() else ""
    if " " in line:
        return line.split(" ", 1)[1]
    return ""


def installed_version(name: str) -> str:
    """返回已安装包的版本（pacman -Q）；未安装返回空。"""
    result = run(["pacman", "-Q", name])
    return parse_pacman_q(result.stdout) if result.ok else ""


def parse_pacman_search(stdout: str) -> list[dict]:
    """解析 `pacman -Ss` 输出，返回 [{name, repo, version, description}, ...]。"""
    results: list[dict] = []
    lines = stdout.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # 标题行：非缩进、含 "repo/name version"
        if not line.strip() or line.startswith(" ") or "/" not in line:
            i += 1
            continue
        repo, rest = line.split("/", 1)
        name, _, rest = rest.partition(" ")
        version = rest.split(" ")[0] if rest else ""
        # 描述行：下一行若缩进则是描述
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
    """按关键词搜索官方仓库。"""
    result = run(["pacman", "-Ss", term])
    if not result.ok:
        return []
    return parse_pacman_search(result.stdout)
