"""渠道决策：决定一个确切包名该从哪个渠道安装。

规则：
- 显式 `--source` 指定时直接用（flatpak 因反向域名命名，只能显式指定）。
- 否则按优先级自动判断：官方仓库 → AUR。
"""

from __future__ import annotations

from .models import Source
from .sources import aur, official

# 渠道名 → Source
SOURCE_BY_NAME = {
    "official": Source.OFFICIAL,
    "flatpak": Source.FLATPAK,
    "aur": Source.AUR,
}


def parse_source(name: str) -> Source | None:
    """把渠道名（official/flatpak/aur）映射为 Source；无效返回 None。"""
    return SOURCE_BY_NAME.get(name)


def decide(name: str, explicit: str | None = None) -> Source | None:
    """决定安装渠道；找不到返回 None。

    - `explicit` 传了渠道名则直接用（无效名返回 None）。
    - 否则：官方仓库命中 → OFFICIAL；AUR 命中 → AUR；都无 → None。
    - flatpak 不参与自动判断（appid 是反向域名，无法由包名精确匹配）。
    """
    if explicit:
        return parse_source(explicit)

    if official.is_available(name):
        return Source.OFFICIAL
    if aur.info(name) is not None:
        return Source.AUR
    return None
