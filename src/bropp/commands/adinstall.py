"""adinstall 命令：装本地文件（统一入口）+ 转非 Arch 包为 pacman 包。

`-U` 映射到本命令：装「本地文件」——pacman 包（.pkg.tar.zst/.xz）透传 `pacman -U`，
其他格式（deb/npm/源码/wine）走各自转换流水线。语义与 pacman 的 `-U`（装本地包）
一致，bropp 只是额外支持更多格式。

`--from` 显式指定来源：
- `--from local`（默认语义）：本地文件 / 目录（自动判 platform + pacman 包透传）
- `--from target`：读 adsearch 落盘的安装目标文档
- `--from aur`：AUR 提取——从 PKGBUILD 提取官方上游 source 自己构建

确认闸门在 pipeline 内（生成脚本之后、makepkg 之前）。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..build import detect_platform, dispatch
from ..execute import confirm, run_live
from ..models import InstallTarget, Platform
from ..paths import cache_home
from ..render import detail, error, phase


def _is_pacman_pkg(path: Path) -> bool:
    """判断是否 pacman 包文件（.pkg.tar.zst / .pkg.tar.xz）。

    只按文件名后缀判断（不检查存在性），文件存在性由调用方单独判断。
    """
    return path.name.endswith((".pkg.tar.zst", ".pkg.tar.xz"))


def _install_pacman_pkg(path: Path) -> None:
    """透传 `pacman -U` 安装本地 pacman 包（对齐 pacman 的 -U 语义）。"""
    phase(f"安装本地 pacman 包：{path.name}")
    if not confirm("确认安装？"):
        detail("已取消")
        return
    run_live(["sudo", "pacman", "-U", "--needed", str(path)])


def _handle_local(arg: str) -> bool:
    """处理本地文件/目录：pacman 包透传，其他走 platform 分派。返回是否已处理。"""
    p = Path(arg)
    if not (p.is_file() or p.is_dir()):
        return False
    if _is_pacman_pkg(p):
        _install_pacman_pkg(p)
        return True
    if p.is_dir():
        target = InstallTarget(name=p.name, platform=Platform.BUILD_SOURCE, asset_url=str(p.resolve()))
        dispatch(target)
        return True
    platform = detect_platform(arg)
    if platform is None:
        error(f"无法识别文件类型：{arg}（当前支持 .pkg.tar.zst / .deb / .tgz / .tar.gz / .zip / .exe / .msi / .appimage）")
        return True  # 已处理（报错），避免继续往下当包名
    target = InstallTarget(name=p.stem, platform=platform, asset_url=str(p.resolve()))
    dispatch(target)
    return True


def run(arg: str, source: str = "local") -> None:
    if source == "aur":
        # AUR 提取：arg 是 AUR 包名
        target = InstallTarget(name=arg, platform=Platform.AUR_EXTRACT, asset_url=arg)
        dispatch(target)
        return

    # git 仓库 URL → 直接走 build-source（clone + 编译）
    from ..build.build_source import is_git_url

    if is_git_url(arg):
        name = arg.rstrip("/").split("/")[-1].replace(".git", "").lower()
        target = InstallTarget(name=name, platform=Platform.BUILD_SOURCE, asset_url=arg)
        dispatch(target)
        return

    if source == "local":
        if _handle_local(arg):
            return
        error(f"本地文件/目录不存在：{arg}")
        return

    # 默认 target：读 adsearch 落盘文档；但本地文件优先（兼容 -U 直接给文件）
    if _handle_local(arg):
        return

    if "/" in arg or Path(arg).suffix:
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
