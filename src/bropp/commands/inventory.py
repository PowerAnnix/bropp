"""inventory command: inventory all foreign packages and produce a migration suggestion list.

Read-only + seeds the state store: installs and uninstalls nothing.
"""

from __future__ import annotations

from ..i18n import T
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
        suggestion = T("inventory.migrate") if in_official else T("inventory.stay_aur")
        items.append(
            {
                "name": name,
                "version": version,
                "official": in_official,
                "suggestion": suggestion,
            }
        )
        # Seed the state store: only create records for packages that don't exist yet, preserving existing review conclusions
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
        T("inventory.flatpak_yes")
        if flatpak.installed()
        else T("inventory.flatpak_no")
    )
    print()
    detail(T("inventory.summary", n=len(foreign), note=flatpak_note))
    detail(T("inventory.state_updated"))
