"""Arch 风格版本比较（vercmp 的简化纯 Python 实现）。

用于判断 AUR 包「是否有新版」——不能用字符串 `!=`，因为 `1.0-10` 与 `1.0-9`
按字典序会判错。这里实现 epoch / pkgver / pkgrel 三段的比较，覆盖 AUR 绝大多数
版本格式（`[epoch:]pkgver[-pkgrel]`）。极端格式可能有偏差，属「必要」程度的简化实现。
"""

from __future__ import annotations

import re


def _rpmvercmp(a: str, b: str) -> int:
    """简化 rpmvercmp：把版本串按「数字段 / 非数字段」切分后逐段比较。

    - 数字段按数值比较（`10` > `9`）；
    - 非数字段按字典序比较；
    - 一段完全相同但另一端还有内容时，更长者更大（`1.0rc1` > `1.0`）。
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
    """拆出 epoch（`1:2.0` 的 `1`）；无 epoch 视为 0。"""
    if ":" in s:
        head, rest = s.split(":", 1)
        try:
            return int(head), rest
        except ValueError:
            return 0, s
    return 0, s


def _split_rel(s: str) -> tuple[str, str | None]:
    """拆出 pkgrel：以最后一个 `-` 分隔，且其后必须是纯数字（可带小数点）。

    `1.0-1` → ("1.0", "1")；`1.0-rc1` → ("1.0-rc1", None)（rc1 不是 pkgrel）。
    """
    if "-" in s:
        head, tail = s.rsplit("-", 1)
        if re.fullmatch(r"\d+(\.\d+)?", tail):
            return head, tail
    return s, None


def vercmp(a: str, b: str) -> int:
    """Arch 风格版本比较，返回 -1（a<b）/ 0（相等）/ 1（a>b）。"""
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
        return -1  # 有 pkgrel 的更新（1.0-1 > 1.0）
    if ra is not None and rb is None:
        return 1
    return 0
