"""adinstall 命令：把非 Arch 生态的软件包转成 pacman 包并安装。

来源由 `--from` 显式指定（默认 target），消除「按参数猜来源」的隐式魔法：
- `--from target`（默认）：读 adsearch 落盘的安装目标文档 `~/.cache/bropp/targets/<name>.json`；
- `--from local`：显式本地文件 / 目录（自动判 platform）；
- `--from aur`：AUR 提取——AUR 源被污染后，从 PKGBUILD 提取官方上游 source 自己构建。

确认闸门在 pipeline 内（生成脚本之后、makepkg 之前）。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..build import detect_platform, dispatch
from ..models import InstallTarget, Platform
from ..paths import cache_home
from ..render import error


def run(arg: str, source: str = "target") -> None:
    if source == "aur":
        # AUR 提取：arg 是 AUR 包名
        target = InstallTarget(name=arg, platform=Platform.AUR_EXTRACT, asset_url=arg)
        dispatch(target)
        return

    if source == "local":
        p = Path(arg)
        if p.is_dir():
            target = InstallTarget(name=p.name, platform=Platform.BUILD_SOURCE, asset_url=str(p.resolve()))
            dispatch(target)
            return
        if p.is_file():
            platform = detect_platform(arg)
            if platform is None:
                error(f"无法识别文件类型：{arg}（当前支持 .deb / .tgz / .tar.gz / .zip / .exe / .msi）")
                return
            target = InstallTarget(name=p.stem, platform=platform, asset_url=str(p.resolve()))
            dispatch(target)
            return
        error(f"本地文件/目录不存在：{arg}")
        return

    # 默认 target：读 adsearch 落盘文档；兼容旧的「直接给本地路径」用法
    p = Path(arg)
    if p.is_file() or p.is_dir():
        # 兼容：未指定 --from 时，本地路径仍可直接识别（历史行为）
        if p.is_dir():
            target = InstallTarget(name=p.name, platform=Platform.BUILD_SOURCE, asset_url=str(p.resolve()))
        else:
            platform = detect_platform(arg)
            if platform is None:
                error(f"无法识别文件类型：{arg}（当前支持 .deb / .tgz / .tar.gz / .zip / .exe / .msi）")
                return
            target = InstallTarget(name=p.stem, platform=platform, asset_url=str(p.resolve()))
        dispatch(target)
        return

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
