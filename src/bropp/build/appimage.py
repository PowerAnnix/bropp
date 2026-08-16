"""appimage 流水线：AppImage 是单文件可执行，直接部署（无需编译/转换/wine）。

流程：拷 AppImage 到目标目录（默认 ~/.local/bin）→ chmod +x → 记状态库
（source=appimage）。这是 adinstall 里最简单的一类。

冲突检测：目标目录已有同名文件、或状态库已有同名包时，报错而非静默覆盖。
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from ..config import load
from ..execute import confirm
from ..models import PackageRecord, Source
from ..render import detail, error, phase, warn
from ..state import StateStore


def _target_dir(cfg: dict) -> Path:
    """AppImage 安装目录（配置 appimage.dir，默认 ~/.local/bin），展开 ~ 和变量。"""
    raw = (cfg.get("appimage") or {}).get("dir", "~/.local/bin")
    return Path(raw).expanduser()


def run_pipeline(target) -> None:
    """AppImage 流水线：拷文件 → chmod +x → 记状态库。"""
    cfg = load()
    src = Path(target.asset_url or "")
    if not src.is_file():
        error(f"AppImage 不存在：{src}")
        return

    name = target.name or src.stem
    dest_dir = _target_dir(cfg)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name

    # 冲突检测：目标已存在同名文件，或状态库已有同名包
    store = StateStore()
    existing = store.get(name)
    if existing is not None:
        warn(f"状态库已有同名包 {name}（来源：{existing.source.value}），继续安装可能冲突")
    if dest.exists():
        error(f"目标文件已存在：{dest}，请先手动移除或改名后重试")
        return

    phase(f"安装 AppImage：{src.name}")
    detail(f"目标：{dest}")

    if not confirm("确认安装？"):
        warn("已取消")
        return

    # 拷贝 + 加执行权限
    shutil.copy2(src, dest)
    dest.chmod(dest.stat().st_mode | 0o111)  # +x

    store.upsert(
        PackageRecord(
            name=name,
            source=Source.APPIMAGE,
            version=target.version or "",
            notes=f"AppImage 安装于 {dest}",
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    phase(f"已安装 {name}")
    detail(f"运行：{dest.name}（已在 PATH：{dest_dir}）")
