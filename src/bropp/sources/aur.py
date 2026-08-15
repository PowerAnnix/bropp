"""AUR 渠道：识别外来包（pacman -Qm）。

AUR 是 pacman 的"外来包"来源之一，但 pacman 只知道它们是外来包，
不知道具体从哪来——这正是 bropp 要补上的溯源信息。
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..net import make_client
from ..util import run


def parse_qm(stdout: str) -> list[tuple[str, str]]:
    """解析 `pacman -Qm` 的输出，返回 [(name, version), ...]。"""
    packages: list[tuple[str, str]] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        name, version = line.split(" ", 1)
        packages.append((name, version))
    return packages


def foreign_packages() -> list[tuple[str, str]]:
    """列出所有外来（AUR / 手动安装）包。"""
    result = run(["pacman", "-Qm"])
    if not result.ok:
        return []
    return parse_qm(result.stdout)


def parse_aur_search(data: dict) -> list[dict]:
    """解析 AUR RPC 搜索结果，返回统一结构的候选列表。"""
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
    """通过 AUR RPC 按关键词搜索；网络/协议错误会抛出异常（由调用方区分失败与无结果）。"""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://aur.archlinux.org/rpc/",
            params={"v": "5", "type": "search", "arg": term},
        )
        resp.raise_for_status()
        return parse_aur_search(resp.json())


def parse_aur_info(data: dict) -> dict | None:
    """解析 AUR RPC info 结果；无结果返回 None。"""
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
    """精确查询某个 AUR 包；不存在返回 None，网络/协议错误抛异常。"""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://aur.archlinux.org/rpc/",
            params={"v": "5", "type": "info", "arg[]": name},
        )
        resp.raise_for_status()
        return parse_aur_info(resp.json())


def parse_aur_info_batch(data: dict) -> dict[str, dict]:
    """解析批量 info 结果，返回 {name: info}。"""
    result: dict[str, dict] = {}
    for r in data.get("results", []):
        info = parse_aur_info({"results": [r]})
        if info:
            result[info["name"]] = info
    return result


def info_batch(names: list[str], timeout: float | None = None) -> dict[str, dict]:
    """批量精确查询 AUR 包，返回 {name: info}；网络/协议错误抛异常。"""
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
    """拉取 AUR 包仓库到 dest，优先增量。返回 (是否成功, 失败简述)。

    - dest 已是 git 仓库 → `git pull --ff-only` 增量更新，复用本地缓存；
    - 否则（首次 / pull 失败，如上游 force-push 导致非 fast-forward、仓库损坏）
      → 删除后全量 `git clone` 兜底。

    增量不仅省时省流量、少打 AUR，`--ff-only` 遇到 force-push 会失败并退化为
    clone，天然能拿到被 force-push 后的最新状态（而非在旧历史上原地打转）。
    env 传子进程环境变量（如代理）；调用方用返回的错误简述做提示。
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
