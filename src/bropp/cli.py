"""CLI 入口：命令分发 + pacman 风格 flag 翻译。

设计原则：
- 子命令为主，AI 只作为命令内部的引擎被按需调用。
- pacman 风格 flag（-S / -Ss / -Syu / -Rs ...）与子命令双轨等价。
"""

from __future__ import annotations

import sys

import typer

from . import __version__
from .settings import DEFAULT_FLAG_MAP

app = typer.Typer(
    name="bropp",
    help="Better Replacement Of Paru —— 多源、可审查的 Arch 辅助包管理工具。",
    add_completion=False,
    no_args_is_help=True,
)


@app.command()
def config(
    dump: bool = typer.Option(False, "--dump", help="生成带注释的示例配置"),
    path: bool = typer.Option(False, "--path", help="显示配置文件路径"),
) -> None:
    """查看有效配置，或用 --dump 生成示例配置。"""
    from .commands import config as config_cmd

    config_cmd.run(dump=dump, path=path)


@app.command()
def search(query: str = typer.Argument(..., help="需求或关键词")) -> None:
    """搜索：把需求/关键词解析为确切的包名与获取途径。"""
    from .commands import search as search_cmd

    search_cmd.run(query)


@app.command()
def install(
    pkg: str = typer.Argument(..., help="要安装的包名"),
    source: str = typer.Option(None, "--source", help="显式指定渠道：official/flatpak/aur"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只审查出报告，不实际安装"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="跳过确认闸门"),
) -> None:
    """从指定源安装确切包（官方仓库 / Flatpak / AUR）。"""
    from .commands import install as install_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    install_cmd.run(pkg, source=source, dry_run=dry_run)


@app.command()
def adsearch(query: str = typer.Argument(..., help="需求或软件名")) -> None:
    """搜"Arch 里没有"的软件（npm/GitHub/deb/wine），产出安装目标。"""
    from .commands import adsearch as adsearch_cmd

    adsearch_cmd.run(query)


@app.command()
def adinstall(
    pkg: str = typer.Argument(..., help="本地文件路径（pacman 包 / deb / exe / 源码）、目录、AUR 包名、或 adsearch 产出的包名"),
    source: str = typer.Option(
        "local",
        "--from",
        help="来源：local=本地文件或目录（默认，pacman 包透传 -U，其余走转换）/ target=读 adsearch 文档 / aur=AUR 提取自己构建",
    ),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="跳过确认闸门"),
) -> None:
    """装本地文件（-U）：pacman 包透传 pacman -U，deb/npm/源码/wine 转成 pacman 包安装；或从 AUR 提取上游源码自己构建。"""
    from .commands import adinstall as adinstall_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    adinstall_cmd.run(pkg, source=source)


@app.command()
def update(
    dry_run: bool = typer.Option(False, "--dry-run", help="只检查不安装"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="跳过确认闸门"),
) -> None:
    """官方 pacman -Syu + Flatpak + AUR 审查更新（只审有变化的包）。"""
    from .commands import update as update_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    update_cmd.run(dry_run=dry_run)


@app.command()
def remove(
    pkg: str = typer.Argument(..., help="要卸载的包名"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只展示不卸载"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="跳过确认闸门"),
) -> None:
    """卸载包，并清理状态库。"""
    from .commands import remove as remove_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    remove_cmd.run(pkg, dry_run=dry_run)


@app.command()
def clean(
    all_cache: bool = typer.Option(False, "--all", help="连有状态缓存（wine prefix / AUR 包目录 / targets）一起删"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="跳过确认闸门"),
) -> None:
    """清理缓存（-Scc）：pacman 包缓存 + bropp 下载缓存；--all 连有状态缓存一起删。"""
    from .commands import clean as clean_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    clean_cmd.run(all_cache=all_cache)


@app.command()
def inventory() -> None:
    """盘点所有 AUR 包，产出迁移建议清单。"""
    from .commands import inventory as inventory_cmd

    inventory_cmd.run()


@app.command()
def status(pkg: str = typer.Argument(None, help="可选：查看某个包的详情")) -> None:
    """读状态库，展示装了哪些包、各走什么渠道。"""
    from .commands import status as status_cmd

    status_cmd.run(pkg)


@app.command()
def report(pkg: str = typer.Argument(..., help="包名")) -> None:
    """查看某个包的历史审查结论。"""
    from .commands import report as report_cmd

    report_cmd.run(pkg)


def _load_flag_map() -> dict:
    """读配置里的 flag 映射；缺失时回退到默认映射。"""
    from .config import load

    return load().get("cli", {}).get("flag_map", DEFAULT_FLAG_MAP)


def main() -> None:
    # 版本号
    if len(sys.argv) > 1 and sys.argv[1] in ("--version", "-V"):
        typer.echo(f"bropp {__version__}")
        raise SystemExit(0)
    # 把 pacman 风格 flag 翻译成对应子命令（映射可由 cli.flag_map 配置）
    flag_map = _load_flag_map()
    if len(sys.argv) > 1 and sys.argv[1] in flag_map:
        orig_flag = sys.argv[1]
        sys.argv[1] = flag_map[orig_flag]
        # `-Scc` 是深度清理（连有状态缓存一起删），等价 clean --all
        if orig_flag == "-Scc":
            sys.argv.insert(2, "--all")
    app()


if __name__ == "__main__":
    main()
