"""adinstall 命令：把非 Arch 生态的软件包转成 pacman 包并安装。

输入两种，按参数自动判断：
- 本地文件路径（`/path/to/xxx.deb`）→ 直接转换；
- 包名（`<name>`）→ 读 adsearch 落盘的安装目标文档 `~/.cache/bropp/targets/<name>.json`。

确认闸门在 pipeline 内（生成脚本之后、makepkg 之前）。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..build import detect_platform, dispatch
from ..models import InstallTarget, Platform
from ..paths import cache_home
from ..render import error


def run(arg: str) -> None:
    p = Path(arg)
    if p.is_file():
        platform = detect_platform(arg)
        if platform is None:
            error(f"无法识别文件类型：{arg}（当前支持 .deb / .tgz / .tar.gz / .zip）")
            return
        target = InstallTarget(name=p.stem, platform=platform, asset_url=str(p.resolve()))
        dispatch(target)
        return

    if p.is_dir():
        # 本地源码目录 → build-source
        target = InstallTarget(name=p.name, platform=Platform.BUILD_SOURCE, asset_url=str(p.resolve()))
        dispatch(target)
        return

    # 不是现存文件/目录：含路径分隔符或带扩展名 → 视为"文件不存在"，而非"包名"
    if "/" in arg or p.suffix:
        error(f"文件不存在：{arg}")
        return

    target_path = cache_home() / "targets" / f"{arg}.json"
    if not target_path.exists():
        error(f"找不到安装目标 {arg}，请先 `bropp adsearch {arg}`")
        return
    try:
        target = InstallTarget.from_dict(json.loads(target_path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, KeyError):
        error(f"安装目标文档损坏：{target_path}")
        return
    dispatch(target)
