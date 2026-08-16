"""update 命令：官方 pacman -Syu + AUR 审查更新 + bropp 自建包更新。

- 官方包：透传 `sudo pacman -Syu`。
- AUR 包：遍历状态库 → 批量查当前版本 → 对比记录版本 → 有更新的
  才 `fetch_repo`（git pull 增量，复用缓存）→ 算 source_hash → 与记录对比，
  变了才跑 checks + AI 审查。
- converted/built/wine 包：执行缓存里的 .BROPUPDATE 脚本（预留，见 _update_managed）。
"""

from __future__ import annotations

import hashlib
import time

from ..checks import run_all as run_checks
from ..checks.pkgbuild import diff_source_sums, parse_arrays, parse_depends
from ..config import load
from ..deps import build_order
from ..execute import confirm, maybe_view_pkgbuild, run_live
from ..models import Source, review_entry
from ..net import subprocess_env
from ..paths import BROPUPDATE, cache_home
from ..render import detail, error, phase, render_update_summary, warn
from ..review.direct import DirectReviewer
from ..score import compute_score_from_config
from ..sources import aur, flatpak
from ..state import StateStore
from ..version import vercmp


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def find_outdated(records: list, infos: dict) -> list[tuple]:
    """找出有新版可用的 AUR 包：[(record, info), ...]。

    版本用 Arch 语义比较（vercmp），而非字符串 `!=`——`1.0-10` 与 `1.0-9`、
    epoch / pkgrel 差异都能正确识别「确有更新」。
    """
    outdated = []
    for r in records:
        if r.source != Source.AUR:
            continue
        cur = infos.get(r.name)
        if cur and cur.get("version") and vercmp(cur["version"], r.version) > 0:
            outdated.append((r, cur))
    return outdated


def run(dry_run: bool = False) -> None:
    """update 命令：官方 pacman -Syu → Flatpak update → AUR 审查更新 → 自建包 .BROPUPDATE。

    各段独立、互不中断（某段为空/失败不影响后续段）。
    """
    cfg = load()
    store = StateStore()

    # 1. 官方系统升级（pacman 自带 [Y/n] 确认）
    phase("官方仓库升级")
    if dry_run:
        detail("将执行：sudo pacman -Syu")
    else:
        run_live(["sudo", "pacman", "-Syu"])

    # 2. Flatpak 更新（flatpak 自带确认；无 flatpak 或未装应用则跳过）
    if flatpak.installed() and flatpak.installed_apps():
        phase("Flatpak 更新")
        if dry_run:
            detail("将执行：flatpak update")
        else:
            run_live(["flatpak", "update"])

    # 3. AUR 更新
    _update_aur(cfg, store, dry_run)

    # 4. bropp 自建包（converted/built/wine）更新：执行 .BROPUPDATE 脚本
    _update_managed(store, dry_run)


def _update_aur(cfg: dict, store: StateStore, dry_run: bool) -> None:
    """AUR 包的审查更新：批量查版本 → 只审有变化的 → 构建 + 安装。"""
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
    deps_map: dict[str, list[str]] = {}
    for r, cur in outdated:
        repo = cache_home() / r.name
        ok, err = aur.fetch_repo(r.name, git_base, repo, env=subprocess_env())
        if not ok:
            warn(f"{r.name}：拉取失败，跳过（{err}）")
            continue
        pkgbuild = repo / "PKGBUILD"
        if not pkgbuild.exists():
            warn(f"{r.name}：无 PKGBUILD，跳过")
            continue
        text = pkgbuild.read_text(encoding="utf-8")
        deps_map[r.name] = parse_depends(text)
        new_hash = _hash(text)
        if new_hash == r.source_hash:
            reviewed.append(
                {"record": r, "info": cur, "hash": new_hash, "review": None, "findings": [], "score": None}
            )
        else:
            snapshot = parse_arrays(text)
            # 字段级 diff：换源 / 校验和变化是确定性红旗（不靠 AI）
            diff_findings = diff_source_sums(r.source_snapshot, snapshot)
            findings = run_checks(repo, cur, text) + diff_findings
            r.source_snapshot = snapshot
            diff_text = "\n".join(f["message"] for f in diff_findings)
            review = DirectReviewer.from_config().review(name=r.name, content=text, diff=diff_text)
            score = compute_score_from_config(findings, cur, review, cfg)
            r.review_history.append(
                review_entry(time.strftime("%Y-%m-%d %H:%M:%S"), review.verdict, score.score, review.summary)
            )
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
    # 按依赖拓扑序构建：被依赖的包先于依赖它的包（A 依赖 B → 先构建 B）
    order = build_order(deps_map)
    by_name = {item["record"].name: item for item in reviewed}

    # 阶段一：逐个构建（装依赖 sudo → makepkg fakeroot 无 root），收集产物
    built_pkgs: list = []
    for name in order:
        item = by_name.get(name)
        if item is None:
            continue
        r = item["record"]
        repo = cache_home() / r.name
        detail(f"构建 {r.name}")
        # PKGBUILD 有变化（需复审）的包，让用户有机会审阅原文
        if item["review"] is not None:
            maybe_view_pkgbuild(repo / "PKGBUILD")
        if run_live(["makepkg", "-s"], cwd=repo, timeout=build_timeout) != 0:
            error(f"{r.name} 装依赖失败，跳过")
            continue
        if run_live(["makepkg", "-f"], cwd=repo, timeout=build_timeout) != 0:
            error(f"{r.name} 构建失败，跳过")
            continue
        from ..commands.install import _find_pkgfile

        pkgfile = _find_pkgfile(repo)
        if pkgfile is None:
            error(f"{r.name} 未找到构建产物，跳过")
            continue
        built_pkgs.append((r, item, pkgfile))

    # 阶段二：统一 pacman -U 安装（sudo 一次），再更新状态库
    if built_pkgs:
        if confirm(f"确认安装 {len(built_pkgs)} 个包？"):
            run_live(
                ["sudo", "pacman", "-U", "--needed"] + [str(p) for _, _, p in built_pkgs],
                timeout=build_timeout,
            )
        for r, item, _pkg in built_pkgs:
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


def _update_managed(store: StateStore, dry_run: bool) -> None:
    """converted/built/wine 包的更新入口——执行 `.BROPUPDATE` 脚本。

    这些包不经 pacman / AUR 追踪，没有标准 git 仓库可 pull，更新依赖 adinstall
    为每个包生成的 `~/.cache/bropp/<name>/.BROPUPDATE`（与 .BROREMOVE 并列）。
    「是否有新版本」的判断交给脚本自身幂等地处理，bropp 只负责在脚本存在时执行。

    现状：仅 git 上游的 built 包（build-source 从 git 仓库编译）会生成
    `.BROPUPDATE`（见 build/build_source.py）；converted / wine 包不自动更新
    （99% 是用户提供的安装包，走手动 `adinstall 新文件` 覆盖更新）。
    """
    managed = [
        r for r in store.list_all()
        if r.source in (Source.CONVERTED, Source.BUILT, Source.WINE)
    ]
    if not managed:
        return
    phase("bropp 自建包更新（.BROPUPDATE）")
    for r in managed:
        script = cache_home() / r.name / BROPUPDATE
        if not script.exists():
            detail(f"{r.name}：无 {BROPUPDATE} 脚本，跳过（converted/wine 包请手动 `adinstall` 新安装包覆盖更新）")
            continue
        detail(f"将执行更新脚本：{script}")
        if dry_run or not confirm(f"更新 {r.name}？"):
            continue
        run_live(["bash", str(script)])
