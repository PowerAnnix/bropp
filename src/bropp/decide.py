"""Channel decision: decide from which channel an exact package name should be installed.

Rules:
- When an explicit `--source` is given, use it directly (flatpak, due to reverse-domain naming, can only be specified explicitly).
- Otherwise judge automatically by priority: official repo → AUR.
"""

from __future__ import annotations

from .models import Source
from .sources import aur, official

# channel name → Source
SOURCE_BY_NAME = {
    "official": Source.OFFICIAL,
    "flatpak": Source.FLATPAK,
    "aur": Source.AUR,
}


def parse_source(name: str) -> Source | None:
    """Map a channel name (official/flatpak/aur) to Source; returns None if invalid."""
    return SOURCE_BY_NAME.get(name)


def decide(name: str, explicit: str | None = None) -> Source | None:
    """Decide the install channel; returns None if none found.

    - If `explicit` passes a channel name, use it directly (invalid name returns None).
    - Otherwise: official repo hit → OFFICIAL; AUR hit → AUR; neither → None.
    - flatpak does not participate in auto-decision (appid is a reverse-domain name, cannot be matched precisely by package name).
    """
    if explicit:
        return parse_source(explicit)

    if official.is_available(name):
        return Source.OFFICIAL
    if aur.info(name) is not None:
        return Source.AUR
    return None
