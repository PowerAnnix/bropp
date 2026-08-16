"""搜索引擎插件包：单个文件 = 一个引擎，可自由增删。

约定（每个引擎文件需暴露）：
- ENGINE_NAME：唯一引擎名（str）；
- search(query, page=1, timeout=None)：发起搜索，返回 [{title, url, content, engine}, ...]。

自动发现：扫描本包内所有 `.py` 模块，收集有 ENGINE_NAME + search 的引擎，
无需在别处注册。新增引擎 = 丢一个文件进来；删除引擎 = 删掉文件。

discover() 返回 {engine_name: module}，供 websearch.py 聚合调用。
"""

from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType


def discover() -> dict[str, ModuleType]:
    """自动发现本包内所有引擎模块，返回 {ENGINE_NAME: module}。

    跳过 __init__ 与没有 ENGINE_NAME/search 的模块（如公共工具模块）。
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
