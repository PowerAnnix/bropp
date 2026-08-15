"""remove 命令：卸载包并清理状态库。

converted/built 包可能有 pacman 追踪不到的运行时文件，故卸载时
先执行 adinstall 生成的 `.BROREMOVE`（若存在）再 `pacman -Rns`。
"""

from __future__ import annotations

from ..decide import decide
from ..execute import confirm, run_live
from ..models import Source
from ..paths import BROREMOVE, cache_home
from ..render import detail, error, phase, warn
from ..state import StateStore


def run(name: str, dry_run: bool = False) -> None:
    store = StateStore()
    record = store.get(name)
    source = record.source if record else None

    if source is None:
        try:
            source = decide(name)
        except Exception:
            source = None
    if source is None:
        error(f"找不到包 {name}（不在状态库，也判定不了渠道）")
        return

    phase(f"卸载 {name}")

    remove_script = cache_home() / name / BROREMOVE
    if source is Source.FLATPAK:
        detail(f"将执行：flatpak uninstall -y {name}")
    else:
        if remove_script.exists():
            detail(f"将先执行移除脚本：{remove_script}")
        detail(f"将执行：sudo pacman -Rns {name}")

    if dry_run:
        detail("（dry-run，未执行）")
        return

    if not confirm("确认卸载？"):
        warn("已取消")
        return

    if source is Source.FLATPAK:
        run_live(["flatpak", "uninstall", "-y", name])
    else:
        if remove_script.exists():
            run_live(["bash", str(remove_script)])
        run_live(["sudo", "pacman", "-Rns", name])

    store.remove(name)
    detail("已从状态库移除")
