"""report 命令：查看某个包的历史审查结论。

只读：读状态库，展示该包的当前结论与历史审查记录（review_history）。
"""

from __future__ import annotations

from ..render import error, render_report
from ..state import StateStore


def run(name: str) -> None:
    store = StateStore()
    record = store.get(name)
    if record is None:
        error(f"状态库中没有 {name}")
        return
    render_report(record)
