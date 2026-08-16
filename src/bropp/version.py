"""Arch-style version comparison (a simplified pure-Python implementation of vercmp).

Used to judge whether an AUR package "has a new version" — string `!=` cannot be used, because `1.0-10` vs `1.0-9`
would be misjudged under lexicographic order. Here epoch / pkgver / pkgrel three-segment comparison is implemented, covering the vast majority of AUR
version formats (`[epoch:]pkgver[-pkgrel]`). Extreme formats may have deviations, which is a "necessary" degree of simplification.
"""

from __future__ import annotations

import re


def _rpmvercmp(a: str, b: str) -> int:
    """Simplified rpmvercmp: split a version string into "numeric / non-numeric segments" and compare segment by segment.

    - numeric segments compared by numeric value (`10` > `9`);
    - non-numeric segments compared lexicographically;
    - when one segment is fully identical but the other still has content, the longer one is greater (`1.0rc1` > `1.0`).
    """
    def _segs(s: str) -> list[str]:
        return re.findall(r"\d+|\D+", s)

    sa, sb = _segs(a), _segs(b)
    for x, y in zip(sa, sb):
        if x.isdigit() and y.isdigit():
            xi, yi = int(x), int(y)
            if xi != yi:
                return -1 if xi < yi else 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(sa) != len(sb):
        return -1 if len(sa) < len(sb) else 1
    return 0


def _split_epoch(s: str) -> tuple[int, str]:
    """Split out the epoch (the `1` of `1:2.0`); no epoch is treated as 0."""
    if ":" in s:
        head, rest = s.split(":", 1)
        try:
            return int(head), rest
        except ValueError:
            return 0, s
    return 0, s


def _split_rel(s: str) -> tuple[str, str | None]:
    """Split out pkgrel: split on the last `-`, and what follows must be pure digits (may have a decimal point).

    `1.0-1` → ("1.0", "1"); `1.0-rc1` → ("1.0-rc1", None) (rc1 is not a pkgrel).
    """
    if "-" in s:
        head, tail = s.rsplit("-", 1)
        if re.fullmatch(r"\d+(\.\d+)?", tail):
            return head, tail
    return s, None


def vercmp(a: str, b: str) -> int:
    """Arch-style version comparison, returns -1 (a<b) / 0 (equal) / 1 (a>b)."""
    ea, a = _split_epoch(a)
    eb, b = _split_epoch(b)
    if ea != eb:
        return -1 if ea < eb else 1

    va, ra = _split_rel(a)
    vb, rb = _split_rel(b)

    c = _rpmvercmp(va, vb)
    if c != 0:
        return c

    if ra is not None and rb is not None:
        return _rpmvercmp(ra, rb)
    if ra is None and rb is not None:
        return -1  # one with a pkgrel is newer (1.0-1 > 1.0)
    if ra is not None and rb is None:
        return 1
    return 0
