"""status 命令：读状态库展示，并与系统状态交叉核对。"""

from __future__ import annotations

from ..models import Source
from ..render import error, render_status, render_status_single
from ..sources import flatpak, official
from ..state import StateStore


def run(pkg: str | None = None) -> None:
    store = StateStore()

    if pkg is not None:
        record = store.get(pkg)
        if record is None:
            error(f"状态库中没有 {pkg}")
            return
        render_status_single(record, _installed(record))
        return

    records = store.list_all()
    flatpak_apps = flatpak.installed_apps()

    def installed(r) -> bool:
        if r.source is Source.FLATPAK:
            return r.name in flatpak_apps
        return official.is_installed(r.name)

    render_status(records, installed)


def _installed(record) -> bool:
    if record.source is Source.FLATPAK:
        return record.name in flatpak.installed_apps()
    return official.is_installed(record.name)
