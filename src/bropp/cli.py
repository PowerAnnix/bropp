"""CLI entry: command dispatch + pacman-style flag translation.

Design principles:
- Subcommands first; AI is only invoked on demand as an engine inside a command.
- pacman-style flags (-S / -Ss / -Syu / -Rs ...) are dual-track equivalents of subcommands.
"""

from __future__ import annotations

import sys

import typer

from . import __version__
from .settings import DEFAULT_FLAG_MAP

app = typer.Typer(
    name="bropp",
    help="Better Replacement Of Paru — multi-source, reviewable Arch helper package manager.",
    add_completion=False,
    no_args_is_help=True,
)


@app.command()
def config(
    dump: bool = typer.Option(False, "--dump", help="Generate a commented sample config"),
    path: bool = typer.Option(False, "--path", help="Show the config file path"),
) -> None:
    """View the effective config, or generate a sample config with --dump."""
    from .commands import config as config_cmd

    config_cmd.run(dump=dump, path=path)


@app.command()
def search(query: str = typer.Argument(..., help="Need or keyword")) -> None:
    """Search: resolve a need/keyword into an exact package name and acquisition channel."""
    from .commands import search as search_cmd

    search_cmd.run(query)


@app.command()
def install(
    pkg: str = typer.Argument(..., help="Package name to install"),
    source: str = typer.Option(None, "--source", help="Explicitly specify channel: official/flatpak/aur"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Only produce a review report, don't install"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="Skip the confirmation gate"),
) -> None:
    """Install an exact package from a specified source (official / Flatpak / AUR)."""
    from .commands import install as install_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    install_cmd.run(pkg, source=source, dry_run=dry_run)


@app.command()
def adsearch(query: str = typer.Argument(..., help="Need or software name")) -> None:
    """Search software "not in Arch" (npm/GitHub/deb/wine), producing an install target."""
    from .commands import adsearch as adsearch_cmd

    adsearch_cmd.run(query)


@app.command()
def adinstall(
    pkg: str = typer.Argument(..., help="Local file path (pacman package / deb / exe / source), directory, AUR package name, or a name produced by adsearch"),
    source: str = typer.Option(
        "local",
        "--from",
        help="Source: local=local file or directory (default, pacman packages pass through -U, the rest convert) / target=read adsearch document / aur=AUR extract and build yourself",
    ),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="Skip the confirmation gate"),
) -> None:
    """Install a local file (-U): pacman packages pass through pacman -U, deb/npm/source/wine convert into pacman packages; or extract upstream source from AUR and build yourself."""
    from .commands import adinstall as adinstall_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    adinstall_cmd.run(pkg, source=source)


@app.command()
def update(
    dry_run: bool = typer.Option(False, "--dry-run", help="Only check, don't install"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="Skip the confirmation gate"),
) -> None:
    """Official pacman -Syu + Flatpak + AUR review update (only review changed packages)."""
    from .commands import update as update_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    update_cmd.run(dry_run=dry_run)


@app.command()
def remove(
    pkg: str = typer.Argument(..., help="Package name to remove"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Only show, don't remove"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="Skip the confirmation gate"),
) -> None:
    """Remove a package and clean up the state store."""
    from .commands import remove as remove_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    remove_cmd.run(pkg, dry_run=dry_run)


@app.command()
def clean(
    all_cache: bool = typer.Option(False, "--all", help="Also remove stateful cache (wine prefix / AUR package dirs / targets)"),
    noconfirm: bool = typer.Option(False, "--noconfirm", help="Skip the confirmation gate"),
) -> None:
    """Clean cache (-Scc): pacman package cache + bropp download cache; --all also removes stateful cache."""
    from .commands import clean as clean_cmd

    if noconfirm:
        from .execute import set_noconfirm

        set_noconfirm(True)
    clean_cmd.run(all_cache=all_cache)


@app.command()
def inventory() -> None:
    """Inventory all AUR packages and produce a migration suggestion list."""
    from .commands import inventory as inventory_cmd

    inventory_cmd.run()


@app.command()
def status(pkg: str = typer.Argument(None, help="Optional: view a specific package's detail")) -> None:
    """Read the state store and show what is installed and via which channel."""
    from .commands import status as status_cmd

    status_cmd.run(pkg)


@app.command()
def report(pkg: str = typer.Argument(..., help="Package name")) -> None:
    """View a package's historical review verdicts."""
    from .commands import report as report_cmd

    report_cmd.run(pkg)


def _load_flag_map() -> dict:
    """Read the flag mapping from config; fall back to the default mapping if absent."""
    from .config import load

    return load().get("cli", {}).get("flag_map", DEFAULT_FLAG_MAP)


def main() -> None:
    # version number
    if len(sys.argv) > 1 and sys.argv[1] in ("--version", "-V"):
        typer.echo(f"bropp {__version__}")
        raise SystemExit(0)
    # translate pacman-style flags into the corresponding subcommand
    # (mapping configurable via cli.flag_map)
    flag_map = _load_flag_map()
    if len(sys.argv) > 1 and sys.argv[1] in flag_map:
        orig_flag = sys.argv[1]
        sys.argv[1] = flag_map[orig_flag]
        # `-Scc` is a deep clean (removes stateful cache too), equivalent to clean --all
        if orig_flag == "-Scc":
            sys.argv.insert(2, "--all")
    app()


if __name__ == "__main__":
    main()
