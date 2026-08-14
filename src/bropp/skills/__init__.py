"""Skills：以 markdown 承载的可复用指令模板。

加载方式与 opencode / pi 的 skill 同构：读 .md、注入系统提示词。
需要跑脚本时由 bropp 自己执行，不交给模型。
"""

from __future__ import annotations

from importlib.resources import files


def load(name: str) -> str:
    """按名字加载一个 skill（不带 .md 后缀）。"""
    return files("bropp.skills").joinpath(f"{name}.md").read_text(encoding="utf-8")
