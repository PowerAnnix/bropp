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
    drop_stderr: bool = False,
) -> CmdResult:
    """运行外部命令，返回结果对象（不抛异常）。

    适合调用 pacman / flatpak / git 这类"失败是正常情况"的命令。
    input 作为 stdin 传入；env 在现有环境基础上覆盖（如代理变量）；cwd 指定工作目录。
    drop_stderr=True 时丢弃 stderr（wine 的 fixme 日志会刷爆 pipe 缓冲区导致卡死）。

    注意：输出按 UTF-8 容错解码（errors="replace"），因为 wine 等命令的中文输出
    常是 GBK，用 text=True 会抛 UnicodeDecodeError。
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
