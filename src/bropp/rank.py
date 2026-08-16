"""Search result relevance ranking.

pacman / AUR / Flatpak all natively return alphabetically sorted lists, and the user often has to scroll a lot
to locate the actually wanted package (e.g. searching "vim" puts `extra/vim` after gvim/neovim).
Here a purely deterministic scoring function re-ranks by relevance, so that "the most likely package" ranks as close to the top as possible.

Scoring principles (predictable > fancy):
- name match weight greater than description match;
- within the name, "whole word / prefix / substring" decrease in order;
- multi-word query accumulates per word;
- on equal scores, AUR ranks by popularity (votes) descending, the rest stay alphabetically stable.
"""

from __future__ import annotations

import re

# word boundaries in package name/description: hyphen, underscore, dot, plus, space
_WORD_SPLIT = re.compile(r"[-_.+ ]+")


def _words(s: str) -> list[str]:
    """Split words by package-name-conventional separators, filtering empty strings."""
    return [w for w in _WORD_SPLIT.split(s) if w]


def score(name: str, description: str, query: str) -> float:
    """Compute the relevance score of a single candidate against the query (higher means more relevant)."""
    q = (query or "").lower().strip()
    if not q:
        return 0.0
    n = (name or "").lower()
    d = (description or "").lower()

    total = 0.0
    for token in _words(q):
        if not token:
            continue

        # name match (primary signal)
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

        # description match (weak signal)
        dwords = _words(d)
        if token in dwords:
            total += 8.0
        elif token in d:
            total += 5.0

    # whole name fully identical, extra bonus
    if n == q:
        total += 10.0
    return total


def _sort_key(item: dict, query: str) -> tuple:
    name = (item.get("name") or "").lower()
    s = score(item.get("name", ""), item.get("description", ""), query)
    votes = item.get("votes") or 0
    return (-s, -votes, name)


def rank(items: list[dict], query: str) -> list[dict]:
    """Re-rank the candidate list by relevance (returns a new list, does not modify the original data)."""
    return sorted(items, key=lambda it: _sort_key(it, query))
