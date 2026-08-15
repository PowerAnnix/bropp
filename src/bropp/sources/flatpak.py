"""Flatpak 渠道。

Flatpak 的命名是反向域名（如 com.obsproject.Studio），与 Arch 包名不一致，
所以"同名替换"的判定比官方仓库复杂，这里先只判断 flatpak 是否可用，
具体的 Flatpak 候选匹配放到 search 命令里实现。
"""

from __future__ import annotations

from ..config import load
from ..net import subprocess_env
from ..util import run


def installed() -> bool:
    """flatpak 是否已安装可用。"""
    return run(["flatpak", "--version"]).ok


def installed_apps() -> list[str]:
    """已安装的 flatpak 应用 ID 列表。"""
    if not installed():
        return []
    result = run(["flatpak", "list", "--app", "--columns=application"])
    if not result.ok:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def app_version(appid: str) -> str:
    """返回已安装 flatpak 应用的版本；失败返回空。"""
    result = run(["flatpak", "info", "--show-version", appid])
    return result.stdout.strip() if result.ok else ""


def parse_flatpak_search(stdout: str) -> list[dict]:
    """解析 `flatpak search --columns=application,description` 输出（制表符分隔）。"""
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
    """通过 flatpak 搜索 Flathub。"""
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
