"""配置读取。

从 ~/.config/bropp/config.toml 读取配置；以 settings.py 的 schema 为默认值，
用户配置与默认值深合并。所有可配置项的定义见 settings.py。
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

from .settings import defaults


def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "")
    if base:
        return Path(base) / "bropp" / "config.toml"
    return Path.home() / ".config" / "bropp" / "config.toml"


def _deep_merge(base: dict, override: dict) -> dict:
    """深合并：嵌套 dict 逐层覆盖，避免浅合并丢失默认子键。"""
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load() -> dict:
    """加载配置：默认值（schema）与用户配置深合并。"""
    path = config_path()
    if not path.exists():
        return defaults()
    user = tomllib.loads(path.read_text(encoding="utf-8"))
    return _deep_merge(defaults(), user)
