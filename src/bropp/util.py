"""Command execution helper: uniformly wraps subprocess, never raises exceptions."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass


@dataclass
class CmdResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def run(
    cmd: list[str],
    timeout: int = 30,
    input: str | None = None,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
    drop_stderr: bool = False,
) -> CmdResult:
    """Run an external command, returns a result object (does not raise exceptions).

    Suitable for calling commands like pacman / flatpak / git where "failure is a normal case".
    input is passed as stdin; env overrides on top of the existing environment (e.g. proxy variables); cwd specifies the working directory.
    When drop_stderr=True, stderr is discarded (wine's fixme logs would flood the pipe buffer and cause a hang).

    Note: output is decoded UTF-8 tolerantly (errors="replace"), because commands like wine often output Chinese
    in GBK, and using text=True would raise UnicodeDecodeError.
    """
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    try:
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL if drop_stderr else subprocess.PIPE,
            timeout=timeout,
            input=input.encode("utf-8") if input is not None else None,
            env=full_env,
            cwd=cwd,
        )
        stdout = p.stdout.decode("utf-8", errors="replace") if p.stdout else ""
        stderr = p.stderr.decode("utf-8", errors="replace") if p.stderr else ""
        return CmdResult(p.returncode, stdout, stderr)
    except FileNotFoundError:
        return CmdResult(127, "", f"command not found: {cmd[0]}")
    except subprocess.TimeoutExpired:
        return CmdResult(124, "", f"timeout: {' '.join(cmd)}")
