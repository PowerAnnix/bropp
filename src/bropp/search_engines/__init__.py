"""Search engine plugin package: one file = one engine, freely add/remove.

Conventions (each engine file must expose):
- ENGINE_NAME: unique engine name (str);
- search(query, page=1, timeout=None): start a search, return [{title, url, content, engine}, ...].

Auto-discovery: scan all `.py` modules in this package, collect engines that have ENGINE_NAME + search,
no need to register elsewhere. Adding an engine = drop in a file; removing an engine = delete the file.

discover() returns {engine_name: module}, for websearch.py to aggregate.
"""

from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType


def discover() -> dict[str, ModuleType]:
    """Auto-discover all engine modules in this package, return {ENGINE_NAME: module}.

    Skip __init__ and modules without ENGINE_NAME/search (e.g. common utility modules).
    """
    engines: dict[str, ModuleType] = {}
    package = __name__
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        name = getattr(module, "ENGINE_NAME", None)
        if name and hasattr(module, "search"):
            engines[name] = module
    return engines
