"""clean command: cache cleanup (corresponds to pacman -Scc).

bropp's cache is split into two categories with different cleanup policies:
- **stateless cache** (safe to delete): pacman's package cache (passthrough `pacman -Scc`), bropp's
  `downloads/` (downloaded installers, purely temporary).
- **stateful cache** (deleting affects management of installed packages): `~/.cache/bropp/<name>/` (AUR package git
  repo + build artifacts + .BROP* scripts), `wine/<name>/` (wine prefix), `targets/`
  (adsearch install target documents).

By default only "stateless" cache is cleaned; `--all` also cleans "stateful" (strong warning + confirmation).
"""

from __future__ import annotations

import shutil

from ..execute import confirm, run_live
from ..i18n import T
from ..paths import cache_home
from ..render import detail, error, phase, warn


def run(all_cache: bool = False) -> None:
    # 1. pacman package cache (passthrough pacman -Scc, pacman has its own confirmation)
    phase(T("clean.pacman_cache"))
    run_live(["sudo", "pacman", "-Scc"])

    # 2. bropp stateless cache: downloads/ (downloaded installers)
    downloads = cache_home() / "downloads"
    if downloads.exists():
        detail(T("clean.remove_downloads", path=downloads))
        shutil.rmtree(downloads)

    # 3. Deep cleanup (--all): stateful cache, strong warning + confirmation
    if all_cache:
        warn(T("clean.all_warn1"))
        warn(T("clean.all_warn2"))
        warn(T("clean.all_warn3"))
        warn(T("clean.all_warn4"))
        if not confirm(T("clean.confirm_all")):
            detail(T("clean.deep_cancelled"))
            return
        for sub in ("targets", "wine"):
            p = cache_home() / sub
            if p.exists():
                detail(T("clean.remove", path=p))
                shutil.rmtree(p)
        # Delete each package directory (<name>/), with downloads already deleted and targets/wine already deleted
        for p in cache_home().iterdir():
            if p.is_dir() and p.name not in ("downloads", "targets", "wine"):
                detail(T("clean.remove", path=p))
                shutil.rmtree(p)

    phase(T("clean.done"))
