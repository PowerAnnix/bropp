"""Channel adapter: where packages come from and how to look them up.

Unified interface (formalized once search/install are implemented):
- search(term) -> candidate list
- available(name) -> whether the exact package name exists in this channel
"""

from __future__ import annotations
