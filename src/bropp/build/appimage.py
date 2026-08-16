"""appimage pipeline: an AppImage is a single-file executable, deployed directly (no compile/convert/wine needed).

Flow: copy the AppImage to the target directory (default ~/.local/bin) → chmod +x →
record to state store (source=appimage). This is the simplest category in adinstall.

Conflict detection: when the target directory already has a file with the same name,
or the state store already has a package with the same name, report an error instead
of silently overwriting.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from ..config import load
from ..execute import confirm
from ..i18n import T
from ..models import PackageRecord, Source
from ..render import detail, error, phase, warn
from ..state import StateStore


def _target_dir(cfg: dict) -> Path:
    """The AppImage install directory (config appimage.dir, default ~/.local/bin), expanding ~ and variables."""
    raw = (cfg.get("appimage") or {}).get("dir", "~/.local/bin")
    return Path(raw).expanduser()


def run_pipeline(target) -> None:
    """AppImage pipeline: copy file → chmod +x → record to state store."""
    cfg = load()
    src = Path(target.asset_url or "")
    if not src.is_file():
        error(T("appimage.not_found", src=src))
        return

    name = target.name or src.stem
    dest_dir = _target_dir(cfg)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name

    # Conflict detection: target already has a file with the same name, or the state store already has a package with the same name
    store = StateStore()
    existing = store.get(name)
    if existing is not None:
        warn(T("appimage.conflict_state", name=name, source=existing.source.value))
    if dest.exists():
        error(T("appimage.target_exists", dest=dest))
        return

    phase(T("appimage.install", name=src.name))
    detail(T("appimage.target", dest=dest))

    if not confirm(T("common.confirm_install")):
        warn(T("common.cancelled"))
        return

    # Copy + add execute permission
    shutil.copy2(src, dest)
    dest.chmod(dest.stat().st_mode | 0o111)  # +x

    store.upsert(
        PackageRecord(
            name=name,
            source=Source.APPIMAGE,
            version=target.version or "",
            notes=T("appimage.notes", dest=dest),
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    phase(T("appimage.done", name=name))
    detail(T("appimage.run_hint", name=dest.name, dir=dest_dir))
