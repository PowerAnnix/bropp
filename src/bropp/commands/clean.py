"""clean 命令：缓存清理（对应 pacman -Scc）。

bropp 的缓存分两类，清理策略不同：
- **无状态缓存**（可安全删）：pacman 的包缓存（透传 `pacman -Scc`）、bropp 的
  `downloads/`（下载的安装包，纯临时）。
- **有状态缓存**（删了影响已装包的管理）：`~/.cache/bropp/<name>/`（AUR 包 git
  仓库 + 构建产物 + .BROP* 脚本）、`wine/<name>/`（wine prefix）、`targets/`
  （adsearch 安装目标文档）。

默认只清「无状态」缓存；`--all` 才连「有状态」一起清（强警告 + 确认）。
"""

from __future__ import annotations

import shutil

from ..execute import confirm, run_live
from ..paths import cache_home
from ..render import detail, error, phase, warn


def run(all_cache: bool = False) -> None:
    # 1. pacman 包缓存（透传 pacman -Scc，pacman 自带确认）
    phase("清理 pacman 包缓存")
    run_live(["sudo", "pacman", "-Scc"])

    # 2. bropp 无状态缓存：downloads/（下载的安装包）
    downloads = cache_home() / "downloads"
    if downloads.exists():
        detail(f"删除下载缓存：{downloads}")
        shutil.rmtree(downloads)

    # 3. 深度清理（--all）：有状态缓存，强警告 + 确认
    if all_cache:
        warn("--all：将删除所有 bropp 缓存，包括：")
        warn("  - AUR 包 git 仓库 / 构建产物 / .BROP* 脚本")
        warn("  - wine prefix（已装 wine 应用将无法运行/卸载）")
        warn("  - adsearch 安装目标文档")
        if not confirm("确认全部删除？"):
            detail("已取消深度清理")
            return
        for sub in ("targets", "wine"):
            p = cache_home() / sub
            if p.exists():
                detail(f"删除 {p}")
                shutil.rmtree(p)
        # 删除每个包目录（<name>/），保留 downloads 已删、targets/wine 已删
        for p in cache_home().iterdir():
            if p.is_dir() and p.name not in ("downloads", "targets", "wine"):
                detail(f"删除 {p}")
                shutil.rmtree(p)

    phase("缓存清理完成")
