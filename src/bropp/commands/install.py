"""install 命令：从指定源安装确切包。

渠道决策见 decide.py；AUR 路径走
「clone → 确定性检查 → AI 审查 → 报告 → 确认 → makepkg」，
并把结论写入状态库（供 update 对比 source_hash）。
"""

from __future__ import annotations

import hashlib
import time

from ..checks import run_all as run_checks
from ..checks.pkgbuild import parse_arrays
from ..config import load
from ..decide import decide
from ..execute import confirm, maybe_view_pkgbuild, run_live
from ..models import PackageRecord, Source, Suggestion, review_entry
from ..net import subprocess_env
from ..paths import cache_home
from ..render import detail, error, phase, render_install_report, warn
from ..review.direct import DirectReviewer
from ..score import compute_score_from_config
from ..sources import aur, flatpak, official
from ..state import StateStore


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
    StateStore().upsert(
        PackageRecord(name=name, source=Source.OFFICIAL, version=official.installed_version(name))
    )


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
    StateStore().upsert(
        PackageRecord(name=appid, source=Source.FLATPAK, version=flatpak.app_version(appid))
    )


def _find_pkgfile(repo) -> object:
    """在构建目录里找 makepkg 产出的包文件（.pkg.tar.zst / .pkg.tar.xz）。

    返回 Path 或 None。makepkg 的产物形如 `<name>-<version>-<arch>.pkg.tar.zst`。
    """
    from pathlib import Path

    matches = sorted(Path(repo).glob("*.pkg.tar.*"))
    return matches[0] if matches else None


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
    ok, err = aur.fetch_repo(name, git_base, repo, env=subprocess_env())
    if not ok:
        error(f"拉取失败：{err}")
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

    # 让用户有机会逐行审阅 PKGBUILD 原文（对齐 paru 的安全行为）
    maybe_view_pkgbuild(pkgbuild_path)

    if not confirm("确认安装？"):
        warn("已取消")
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    # 三段拆分：装依赖（sudo）→ 构建（fakeroot 无 root）→ 安装（sudo），
    # 构建阶段彻底无 root 弹窗（对齐 paru 体验）。
    if run_live(["makepkg", "-s"], cwd=repo, timeout=build_timeout) != 0:
        error("装构建依赖失败")
        return
    if run_live(["makepkg", "-f"], cwd=repo, timeout=build_timeout) != 0:
        error("构建失败")
        return
    # 找到构建产物（*.pkg.tar.zst / *.pkg.tar.xz），用 pacman -U 安装
    pkgfile = _find_pkgfile(repo)
    if pkgfile is None:
        error("未找到构建产物，无法安装")
        return
    run_live(["sudo", "pacman", "-U", "--needed", str(pkgfile)], timeout=build_timeout)

    source_hash = hashlib.sha256(pkgbuild_text.encode("utf-8")).hexdigest()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    store = StateStore()
    # 重装场景：保留已有审查历史，追加本次结论（而非整体覆盖丢失历史）
    existing = store.get(name)
    history = list(existing.review_history) if existing else []
    history.append(review_entry(now, review.verdict, score.score, review.summary))
    store.upsert(
        PackageRecord(
            name=name,
            source=Source.AUR,
            version=info.get("version", ""),
            verdict=review.verdict,
            source_hash=source_hash,
            source_snapshot=parse_arrays(pkgbuild_text),
            last_reviewed_at=now,
            notes=review.summary,
            score=score.score,
            suggestion=score.suggestion,
            review_history=history,
        )
    )
    phase(f"已安装 {name}")
    detail("已写入状态库")
