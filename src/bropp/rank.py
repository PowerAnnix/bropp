"""搜索结果相关度排序。

pacman / AUR / Flatpak 原生返回的都是字母序列表，用户往往要滚动很久
才能定位到真正想要的包（如搜 "vim" 时 `extra/vim` 排在 gvim/neovim 之后）。
这里用纯确定性的打分函数按相关度重排，让"最可能的那个包"尽量靠前。

打分原则（可预测 > 花哨）：
- 名称匹配权重大于描述匹配；
- 名称里"整词/前缀/子串"依次递减；
- 多词查询逐词累加；
- 得分相同时，AUR 按人气（votes）降序，其余保持字母序稳定。
"""

from __future__ import annotations

import re

# 包名/描述里的词边界：连字符、下划线、点、加号、空格
_WORD_SPLIT = re.compile(r"[-_.+ ]+")


def _words(s: str) -> list[str]:
    """按包名习惯的分隔符切词，过滤空串。"""
    return [w for w in _WORD_SPLIT.split(s) if w]


def score(name: str, description: str, query: str) -> float:
    """计算单个候选与查询的相关度得分（越高越相关）。"""
    q = (query or "").lower().strip()
    if not q:
        return 0.0
    n = (name or "").lower()
    d = (description or "").lower()

    total = 0.0
    for token in _words(q):
        if not token:
            continue

        # 名称匹配（主信号）
        if n == token:
            total += 100.0
        elif n.startswith(token):
            total += 60.0
        else:
            nwords = _words(n)
            if token in nwords:
                total += 55.0
            elif any(w.startswith(token) for w in nwords):
                total += 40.0
            elif token in n:
                total += 30.0

        # 描述匹配（弱信号）
        dwords = _words(d)
        if token in dwords:
            total += 8.0
        elif token in d:
            total += 5.0

    # 整名完全一致，额外奖励
    if n == q:
        total += 10.0
    return total


def _sort_key(item: dict, query: str) -> tuple:
    name = (item.get("name") or "").lower()
    s = score(item.get("name", ""), item.get("description", ""), query)
    votes = item.get("votes") or 0
    return (-s, -votes, name)


def rank(items: list[dict], query: str) -> list[dict]:
    """按相关度重排候选列表（返回新列表，不改动原数据）。"""
    return sorted(items, key=lambda it: _sort_key(it, query))
