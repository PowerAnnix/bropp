"""执行器：真正运行安装命令 + 确认闸门。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import load


def confirm(prompt: str) -> bool:
    """人工确认闸门；config.confirm=False 时自动放行。"""
    if not load().get("confirm", True):
        return True
    try:
        ans = input(f"{prompt} [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes", "是")


def run_live(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float | None = None,
) -> int:
    """透传 stdout/stderr 运行命令（用于 makepkg / pacman / flatpak）。

    timeout 为 None 时不设超时（保留给交互式 pacman/flatpak）；构建类命令
    （makepkg）由调用方传入 build.timeout，防止挂死。超时返回 124（同 timeout 约定）。
    """
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    try:
        return subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=full_env,
            timeout=timeout,
        ).returncode
    except subprocess.TimeoutExpired:
        return 124
