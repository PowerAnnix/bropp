"""update 命令：官方 pacman -Syu + AUR 审查更新（只审有变化的包）。

AUR 部分：遍历状态库 → 批量查当前版本 → 对比记录版本 → 有更新的
才 clone → 算 source_hash → 与记录对比，变了才跑 checks + AI 审查。
"""

from __future__ import annotations

import hashlib
import shutil
import time

from ..checks import run_all as run_checks
from ..config import load
from ..execute import confirm, run_live
from ..models import Source
from ..net import subprocess_env
from ..paths import cache_home
from ..render import detail, error, phase, render_update_summary, warn
from ..review.direct import DirectReviewer
from ..score import compute_score_from_config
from ..sources import aur
from ..state import StateStore
from ..util import run as capture


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def find_outdated(records: list, infos: dict) -> list[tuple]:
    """找出有新版可用的 AUR 包：[(record, info), ...]。"""
    outdated = []
    for r in records:
        if r.source != Source.AUR:
            continue
        cur = infos.get(r.name)
        if cur and cur.get("version") and cur["version"] != r.version:
            outdated.append((r, cur))
    return outdated


def run(dry_run: bool = False) -> None:
    cfg = load()
    store = StateStore()

    # 1. 官方系统升级（pacman 自带 [Y/n] 确认）
    phase("官方仓库升级")
    if dry_run:
        detail("将执行：sudo pacman -Syu")
    else:
        run_live(["sudo", "pacman", "-Syu"])

    # 2. AUR 更新
    phase("检查 AUR 更新")
    aur_records = [r for r in store.list_all() if r.source == Source.AUR]
    if not aur_records:
        detail("状态库中没有 AUR 包")
        return

    try:
        infos = aur.info_batch([r.name for r in aur_records])
    except Exception as e:
        error(f"查询 AUR 失败：{e}")
        return

    outdated = find_outdated(aur_records, infos)
    if not outdated:
        detail("所有 AUR 包均是最新")
        return

    detail(f"发现 {len(outdated)} 个可更新的 AUR 包")

    git_base = (cfg.get("build") or {}).get("aur_git_base", "https://aur.archlinux.org")
    reviewed: list[dict] = []
    for r, cur in outdated:
        repo = cache_home() / r.name
        if repo.exists():
            shutil.rmtree(repo)
        clone = capture(["git", "clone", f"{git_base}/{r.name}.git", str(repo)], env=subprocess_env())
        if not clone.ok:
            warn(f"{r.name}：clone 失败，跳过")
            continue
        pkgbuild = repo / "PKGBUILD"
        if not pkgbuild.exists():
            warn(f"{r.name}：无 PKGBUILD，跳过")
            continue
        text = pkgbuild.read_text(encoding="utf-8")
        new_hash = _hash(text)
        if new_hash == r.source_hash:
            reviewed.append(
                {"record": r, "info": cur, "hash": new_hash, "review": None, "findings": [], "score": None}
            )
        else:
            findings = run_checks(repo, cur, text)
            review = DirectReviewer.from_config().review(name=r.name, content=text)
            score = compute_score_from_config(findings, cur, review, cfg)
            reviewed.append(
                {"record": r, "info": cur, "hash": new_hash, "review": review, "findings": findings, "score": score}
            )

    render_update_summary(reviewed)

    if dry_run:
        detail("（dry-run，未执行安装）")
        return

    if not confirm("确认更新这些包？"):
        warn("已取消")
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    for item in reviewed:
        r = item["record"]
        repo = cache_home() / r.name
        detail(f"构建 {r.name}")
        run_live(["makepkg", "-si"], cwd=repo, timeout=build_timeout)
        r.version = item["info"]["version"]
        r.source_hash = item["hash"]
        if item["review"] is not None:
            r.verdict = item["review"].verdict
            r.notes = item["review"].summary
        if item["score"] is not None:
            r.score = item["score"].score
            r.suggestion = item["score"].suggestion
        r.last_reviewed_at = time.strftime("%Y-%m-%d %H:%M:%S")
        store.upsert(r)

    phase("AUR 更新完成")
