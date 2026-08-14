"""install 命令：从指定源安装确切包。

渠道决策见 decide.py；AUR 路径走
「clone → 确定性检查 → AI 审查 → 报告 → 确认 → makepkg」，
并把结论写入状态库（供 update 对比 source_hash）。
"""

from __future__ import annotations

import hashlib
import shutil
import time

from ..checks import run_all as run_checks
from ..config import load
from ..decide import decide
from ..execute import confirm, run_live
from ..models import PackageRecord, Source, Suggestion
from ..net import subprocess_env
from ..paths import cache_home
from ..render import detail, error, phase, render_install_report, warn
from ..review.direct import DirectReviewer
from ..score import compute_score_from_config
from ..sources import aur
from ..state import StateStore
from ..util import run as capture


def run(name: str, source: str | None = None, dry_run: bool = False) -> None:
    try:
        channel = decide(name, explicit=source)
    except Exception as e:
        error(f"判断渠道时网络出错：{e}")
        return
    if channel is None:
        error(f"未找到包 {name}，可用 `bropp search` 查询")
        return
    if channel is Source.OFFICIAL:
        _official(name, dry_run)
    elif channel is Source.FLATPAK:
        _flatpak(name, dry_run)
    elif channel is Source.AUR:
        _aur(name, dry_run)


def _official(name: str, dry_run: bool) -> None:
    phase(f"安装官方仓库包：{name}")
    detail(f"将执行：sudo pacman -S {name}")
    if dry_run:
        detail("（dry-run，未执行安装）")
        return
    if not confirm("继续安装？"):
        warn("已取消")
        return
    run_live(["sudo", "pacman", "-S", name])
    StateStore().upsert(PackageRecord(name=name, source=Source.OFFICIAL))


def _flatpak(appid: str, dry_run: bool) -> None:
    phase(f"安装 Flatpak：{appid}")
    detail(f"将执行：flatpak install -y {appid}")
    if dry_run:
        detail("（dry-run，未执行安装）")
        return
    if not confirm("继续安装？"):
        warn("已取消")
        return
    run_live(["flatpak", "install", "-y", appid])
    StateStore().upsert(PackageRecord(name=appid, source=Source.FLATPAK))


def _aur(name: str, dry_run: bool) -> None:
    cfg = load()
    try:
        info = aur.info(name)
    except Exception as e:
        error(f"查询 AUR 失败：{e}")
        return
    if info is None:
        error(f"AUR 无此包 {name}")
        return

    git_base = (cfg.get("build") or {}).get("aur_git_base", "https://aur.archlinux.org")
    repo = cache_home() / name
    if repo.exists():
        shutil.rmtree(repo)
    clone = capture(["git", "clone", f"{git_base}/{name}.git", str(repo)], env=subprocess_env())
    if not clone.ok:
        error(f"clone 失败：{clone.stderr.strip()[:200]}")
        return

    pkgbuild_path = repo / "PKGBUILD"
    if not pkgbuild_path.exists():
        error("仓库里没有 PKGBUILD")
        return
    pkgbuild_text = pkgbuild_path.read_text(encoding="utf-8")

    findings = run_checks(repo, info, pkgbuild_text)
    reviewer = DirectReviewer.from_config()
    review = reviewer.review(name=name, content=pkgbuild_text)
    score = compute_score_from_config(findings, info, review, cfg)

    render_install_report(name, info, findings, review, score)

    if dry_run:
        detail("（dry-run，未执行安装）")
        return

    if score.suggestion is Suggestion.AVOID:
        warn(f"该包综合评分 {score.score} 分，存在较高风险（建议等级：不建议）")
        detail("建议：切换安装途径（官方仓库 / Flatpak / 自己构建），或自行复核 PKGBUILD 后再决定")
        detail(f"PKGBUILD 位置：{pkgbuild_path}")

    if not confirm("确认安装？"):
        warn("已取消")
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    run_live(["makepkg", "-si"], cwd=repo, timeout=build_timeout)

    source_hash = hashlib.sha256(pkgbuild_text.encode("utf-8")).hexdigest()
    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.AUR,
            version=info.get("version", ""),
            verdict=review.verdict,
            source_hash=source_hash,
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
            notes=review.summary,
            score=score.score,
            suggestion=score.suggestion,
        )
    )
    phase(f"已安装 {name}")
    detail("已写入状态库")
