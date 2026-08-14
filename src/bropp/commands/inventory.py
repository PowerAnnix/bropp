"""inventory 命令：盘点所有外来包，产出迁移建议清单。

只读 + 播种状态库：不安装、不卸载任何东西。
"""

from __future__ import annotations

from ..models import PackageRecord, Source, Verdict
from ..render import detail, render_inventory
from ..sources import aur, flatpak, official
from ..state import StateStore


def run() -> None:
    store = StateStore()
    foreign = aur.foreign_packages()

    items: list[dict] = []
    for name, version in foreign:
        in_official = official.is_available(name)
        suggestion = "可迁官方仓库" if in_official else "留在 AUR"
        items.append(
            {
                "name": name,
                "version": version,
                "official": in_official,
                "suggestion": suggestion,
            }
        )
        # 播种状态库：只为尚不存在的包建立记录，保留已有审查结论
        if store.get(name) is None:
            store.upsert(
                PackageRecord(
                    name=name,
                    source=Source.AUR,
                    version=version,
                    verdict=Verdict.UNKNOWN,
                )
            )

    render_inventory(items)

    flatpak_note = (
        "Flatpak 已安装，可用 `bropp search` 检查 Flatpak 替代。"
        if flatpak.installed()
        else "未检测到 Flatpak；如需 Flatpak 替代可先安装 flatpak。"
    )
    print()
    detail(f"共 {len(foreign)} 个外来包。{flatpak_note}")
    detail("状态库已更新。")
