"""config 命令：查看有效配置 / 生成示例配置。"""

from __future__ import annotations

import json

from ..config import config_path, load
from ..settings import sample_toml


def run(dump: bool = False, path: bool = False) -> None:
    if path:
        print(config_path())
        return
    if dump:
        print(sample_toml())
        return
    print(json.dumps(load(), ensure_ascii=False, indent=2))
