"""确定性安全检查：不靠 AI，机器一眼看穿的信号。

run_all 汇总 git / metadata / pkgbuild 三组检查的结果。
每个发现是 {"severity": high|medium|low|info, "message": str}。
"""

from __future__ import annotations

from pathlib import Path

from . import git_checks, metadata, pkgbuild


def run_all(repo: Path, info: dict | None, pkgbuild_text: str) -> list[dict]:
    findings: list[dict] = []
    findings += git_checks.committed_binaries(repo)
    findings += git_checks.single_commit(repo)
    findings += metadata.analyze(info)
    findings += pkgbuild.analyze_pkgbuild(pkgbuild_text)
    return findings
