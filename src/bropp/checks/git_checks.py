"""Git-level checks: committed binaries, single commit (suspected squash/force-push)."""

from __future__ import annotations

from pathlib import Path

from ..util import run


def committed_binaries(repo: Path) -> list[dict]:
    """Detect whether binary files (ELF, etc.) are committed in the repository."""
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
    """Detect whether the repository has only 1 commit (history may have been wiped by squash/force-push)."""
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
