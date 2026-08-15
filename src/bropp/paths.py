"""XDG 路径：数据 / 缓存 / 配置目录。"""

from __future__ import annotations

import os
from pathlib import Path

# 缓存目录内「单个包」目录（~/.cache/bropp/<name>/）下的脚本名约定。
# 与 adinstall 生成的 .BROPBUILD 同族，统一从这里的常量取，避免各处硬编码字符串。
# - .BROPBUILD：构建脚本（与 PKGBUILD 同构，`makepkg -p .BROPBUILD` 执行）
# - .BROREMOVE：卸载脚本，清理 pacman 追踪不到的副作用（wine prefix 等）
# - .BROPUPDATE：更新脚本——converted/built/wine 包不经 pacman/AUR 追踪，
#   更新靠脚本自身幂等地判断/执行（预留，adinstall 落地后启用）
BROPBUILD = ".BROPBUILD"
BROREMOVE = ".BROREMOVE"
BROPUPDATE = ".BROPUPDATE"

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
