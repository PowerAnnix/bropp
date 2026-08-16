"""Config loading.

Reads config from ~/.config/bropp/config.toml; uses the settings.py schema as
defaults and deep-merges user config over the defaults. All configurable items
are defined in settings.py.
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
    """Deep merge: nested dicts are merged layer by layer so defaults are not lost."""
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load() -> dict:
    """Load config: deep-merge defaults (schema) with user config."""
    path = config_path()
    if not path.exists():
        return defaults()
    user = tomllib.loads(path.read_text(encoding="utf-8"))
    return _deep_merge(defaults(), user)
