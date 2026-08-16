"""Deterministic security checks: signals a machine can spot at a glance, without AI.

run_all aggregates the results of the git / metadata / pkgbuild three groups of checks.
Each finding is {"severity": high|medium|low|info, "message": str}.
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
