"""执行器：真正运行安装命令 + 确认闸门。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import load

# 全局「跳过确认」开关：cli 入口解析到 --noconfirm 时置 True，本次进程内生效。
# 用模块变量而非到处传参，避免污染各命令函数签名。
_noconfirm = False


def set_noconfirm(value: bool) -> None:
    """设置本次进程的「跳过确认」开关（--noconfirm）。"""
    global _noconfirm
    _noconfirm = value


def confirm(prompt: str) -> bool:
    """人工确认闸门；config.confirm=False 或 --noconfirm 时自动放行。"""
    if _noconfirm:
        return True
    if not load().get("confirm", True):
        return True
    try:
        ans = input(f"{prompt} [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes", "是")


def maybe_view_pkgbuild(path: Path) -> None:
    """询问用户是否查看 PKGBUILD 原文，是则用 $PAGER（或 less）展示。

    对齐 paru 的安全行为：安装 AUR 包前让用户有机会逐行审阅 PKGBUILD，
    而非只看 AI 审查结论。config.confirm=False 时跳过（静默不展示）。
    """
    if not load().get("confirm", True):
        return
    try:
        ans = input(":: 是否查看 PKGBUILD 原文？[Y/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return
    if ans not in ("", "y", "yes", "是"):
        return
    pager = os.environ.get("PAGER", "less")
    try:
        subprocess.run([pager, str(path)], check=False)
    except (FileNotFoundError, OSError):
        # 无 pager（如无 less）时回退直接打印
        print(path.read_text(encoding="utf-8", errors="replace"))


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
