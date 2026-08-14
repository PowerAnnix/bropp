"""状态库：本地 JSON、带版本号、原子写入。

状态库是 bropp 的"记忆"，让工具不依赖任何 AI 的上下文。
每次审查的结论都落盘，更新时只审"变化了的部分"（对比 source_hash）。
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from .models import PackageRecord

STATE_VERSION = 1


def _data_home() -> Path:
    base = os.environ.get("XDG_DATA_HOME", "")
    if base:
        return Path(base) / "bropp"
    return Path.home() / ".local" / "share" / "bropp"


class StateStore:
    """读写状态库文件。"""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (_data_home() / "state.json")

    @staticmethod
    def _empty() -> dict:
        return {"version": STATE_VERSION, "packages": {}}

    def load(self) -> dict:
        if not self.path.exists():
            return self._empty()
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return self._empty()

    def save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 原子写入：先写临时文件再 rename，避免写一半导致状态库损坏
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def get(self, name: str) -> Optional[PackageRecord]:
        raw = self.load()["packages"].get(name)
        return PackageRecord.from_dict(raw) if raw else None

    def upsert(self, record: PackageRecord) -> None:
        data = self.load()
        data["packages"][record.name] = record.to_dict()
        self.save(data)

    def remove(self, name: str) -> None:
        data = self.load()
        data["packages"].pop(name, None)
        self.save(data)

    def list_all(self) -> list[PackageRecord]:
        data = self.load()
        return [PackageRecord.from_dict(r) for r in data["packages"].values()]
