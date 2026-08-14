"""git 层面检查：提交的二进制、单 commit（疑似 squash/force-push）。"""

from __future__ import annotations

from pathlib import Path

from ..util import run


def committed_binaries(repo: Path) -> list[dict]:
    """检测仓库里是否提交了二进制文件（ELF 等）。"""
    findings: list[dict] = []
    result = run(["git", "-C", str(repo), "ls-files"])
    if not result.ok:
        return findings
    for rel in result.stdout.splitlines():
        rel = rel.strip()
        if not rel:
            continue
        f = repo / rel
        if not f.is_file():
            continue
        fr = run(["file", "-b", str(f)])
        desc = fr.stdout.strip()
        if "ELF" in desc:
            findings.append(
                {"severity": "high", "message": f"仓库提交了二进制文件：{rel}（{desc[:60]}）"}
            )
    return findings


def single_commit(repo: Path) -> list[dict]:
    """检测仓库是否只有 1 个提交（历史可能被 squash/force-push 抹除）。"""
    result = run(["git", "-C", str(repo), "rev-list", "--count", "HEAD"])
    if not result.ok:
        return []
    try:
        n = int(result.stdout.strip())
    except ValueError:
        return []
    if n == 1:
        return [
            {
                "severity": "medium",
                "message": "仓库只有 1 个提交（历史可能被 squash/force-push 抹除）",
            }
        ]
    return []
