"""XDG 路径：数据 / 缓存 / 配置目录。"""

from __future__ import annotations

import os
from pathlib import Path

_ENV = {
    "data": "XDG_DATA_HOME",
    "cache": "XDG_CACHE_HOME",
    "config": "XDG_CONFIG_HOME",
}
_DEFAULT = {
    "data": ".local/share",
    "cache": ".cache",
    "config": ".config",
}


def _home(kind: str) -> Path:
    base = os.environ.get(_ENV[kind], "")
    if base:
        return Path(base) / "bropp"
    return Path.home() / _DEFAULT[kind] / "bropp"


def data_home() -> Path:
    return _home("data")


def cache_home() -> Path:
    return _home("cache")


def config_home() -> Path:
    return _home("config")
