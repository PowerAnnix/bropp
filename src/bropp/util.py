"""命令运行辅助：统一封装 subprocess，永不抛异常。"""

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
) -> CmdResult:
    """运行外部命令，返回结果对象（不抛异常）。

    适合调用 pacman / flatpak / git 这类"失败是正常情况"的命令。
    input 作为 stdin 传入；env 在现有环境基础上覆盖（如代理变量）；cwd 指定工作目录。
    """
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            input=input,
            env=full_env,
            cwd=cwd,
        )
        return CmdResult(p.returncode, p.stdout, p.stderr)
    except FileNotFoundError:
        return CmdResult(127, "", f"command not found: {cmd[0]}")
    except subprocess.TimeoutExpired:
        return CmdResult(124, "", f"timeout: {' '.join(cmd)}")
