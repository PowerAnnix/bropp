"""Executor: actually run install commands + the confirmation gate."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import load
from .i18n import T

# Global "skip confirmation" switch: set to True when the CLI entry parses
# --noconfirm, effective for the current process. A module variable avoids
# threading a parameter through every command function signature.
_noconfirm = False


def set_noconfirm(value: bool) -> None:
    """Set the "skip confirmation" switch for this process (--noconfirm)."""
    global _noconfirm
    _noconfirm = value


def confirm(prompt: str) -> bool:
    """Human confirmation gate; auto-passes when config.confirm=False or --noconfirm."""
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
    """Ask whether to view the PKGBUILD source, showing it via $PAGER (or less) if yes.

    Aligns with paru's safety behavior: before installing an AUR package, give the
    user a chance to review the PKGBUILD line by line, not just the AI verdict.
    Skipped (silent) when config.confirm=False.
    """
    if not load().get("confirm", True):
        return
    try:
        ans = input(f":: {T('execute.view_pkgbuild_prompt')}").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return
    if ans not in ("", "y", "yes", "是"):
        return
    pager = os.environ.get("PAGER", "less")
    try:
        subprocess.run([pager, str(path)], check=False)
    except (FileNotFoundError, OSError):
        # fall back to printing directly when no pager (e.g. no less)
        print(path.read_text(encoding="utf-8", errors="replace"))


def run_live(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float | None = None,
) -> int:
    """Run a command passing through stdout/stderr (for makepkg / pacman / flatpak).

    timeout=None means no timeout (reserved for interactive pacman/flatpak); build
    commands (makepkg) get build.timeout from the caller to prevent hanging. On
    timeout returns 124 (same convention as the timeout command).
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
