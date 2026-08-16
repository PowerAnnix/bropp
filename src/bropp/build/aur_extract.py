"""aur-extract 流水线：AUR 源被污染后，从 PKGBUILD 提取官方上游 source 自己构建。

定位（生存策略，不是常态安装）：当用户怀疑或已确认某个 AUR 仓库被污染
（恶意 PKGBUILD / 毒 source），但上游官方源码仍可信时，走这条路：
- 只继承 PKGBUILD 里「source + sha256sums + depends」这些客观可验证的部分；
- 把「build() / package()」这段可能藏毒的逻辑交给 LLM 重新干净地写一遍；
- 产出 .BROP* 三件套，从此自己管理构建，彻底脱离那个可能持续被污染的 AUR 仓库。

关键护栏：
- 提取前用 check_blocked_source 核对 source 是否命中「已知毒库」黑名单，
  命中则直接拒绝并建议改从 git / 其他途径获取；
- 沿用 source+sums 意味着 source 指向毒源时护栏无能为力，故生成后必须
  高亮展示上游 URL 供用户核对，人工确认闸门不可省。

纯函数（extract_source_sums）可单测；run_pipeline 是编排层。
"""

from __future__ import annotations

import time
from pathlib import Path

from ..checks.pkgbuild import check_blocked_source, parse_arrays, parse_depends
from ..config import load
from ..execute import confirm, run_live
from ..llm import llm_from_config
from ..models import PackageRecord, Source
from ..paths import BROPBUILD, cache_home
from ..render import detail, error, phase, warn
from ..skills import load as load_skill
from ..sources import aur
from ..state import StateStore
from ..util import run


def extract_source_sums(pkgbuild_text: str) -> tuple[list[str], list[str]]:
    """从 PKGBUILD 提取 (source, sums) 数组。

    复用 checks.pkgbuild.parse_arrays（只认行首 `source=(...)` 字面量）；
    sums 按优先级取 sha256sums → b2sums → ... → cksums。
    提取不到时返回空列表（调用方据此降级提示）。
    """
    arrays = parse_arrays(pkgbuild_text)
    sources = arrays.get("source", [])
    sums = (
        arrays.get("sha256sums")
        or arrays.get("b2sums")
        or arrays.get("sha512sums")
        or arrays.get("sha384sums")
        or arrays.get("sha224sums")
        or arrays.get("md5sums")
        or arrays.get("cksums")
        or []
    )
    return sources, sums


def _llm_generate_bropbuild(llm, *, name, pkgbuild_text, depends) -> str:
    """单次 LLM 把 PKGBUILD 翻译成 .BROPBUILD（沿用 source/sums，重写 build 逻辑）。"""
    system = load_skill("aur_extract")
    user = (
        f"目标包名：{name}\n"
        f"依赖清单（已解析）：{' '.join(depends) if depends else '（无）'}\n\n"
        f"原始 PKGBUILD 内容（仅作参考，source/sums/depends 照抄，build/package 重写）：\n"
        f"{pkgbuild_text}\n"
    )
    from .build_source import clean_bropbuild

    return clean_bropbuild(llm.complete(system, user))


def run_pipeline(target) -> None:
    """aur-extract 完整流水线：拉 PKGBUILD → 毒库检测 → LLM 翻译 .BROPBUILD → 确认 → makepkg → 记状态库。"""
    cfg = load()
    name = target.name or ""
    if not name:
        error("缺少包名")
        return

    llm = llm_from_config(cfg)
    if llm is None:
        error("aur-extract 依赖 LLM 生成构建脚本，请先配置 [review] provider/model/api_key_env")
        return

    # 1. 拉 AUR PKGBUILD（只读，增量）
    git_base = (cfg.get("build") or {}).get("aur_git_base", "https://aur.archlinux.org")
    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)
    repo_dir = workdir / "_aur"
    ok, err = aur.fetch_repo(name, git_base, repo_dir)
    if not ok:
        error(f"拉取 AUR 包 {name} 失败：{err or '未知错误'}")
        return
    pkgbuild_path = repo_dir / "PKGBUILD"
    if not pkgbuild_path.exists():
        error(f"AUR 包 {name} 仓库为空（可能已改名/废弃），无 PKGBUILD")
        return
    pkgbuild_text = pkgbuild_path.read_text(encoding="utf-8", errors="replace")

    # 2. 提取 source/sums + 依赖
    sources, sums = extract_source_sums(pkgbuild_text)
    depends = parse_depends(pkgbuild_text)
    if not sources:
        error("无法从 PKGBUILD 提取 source（结构复杂或非字面量数组），无法自动提取，请手动审查")
        return

    # 3. 毒库黑名单检测
    blocked = (cfg.get("sources") or {}).get("blocked_sources", [])
    blocked_findings = check_blocked_source(sources, blocked)
    if blocked_findings:
        for f in blocked_findings:
            error(f["message"])
        warn("该 AUR 源已被污染，建议抛弃此 AUR 包，改从 git 或其他途径获取")
        return

    # 4. LLM 翻译 .BROPBUILD
    phase(f"AUR 提取：{name}")
    detail(f"上游 source：{'、'.join(sources)}")
    detail(f"校验和字段数：{len(sums)} · 依赖：{len(depends)} 项")
    try:
        bropbuild = _llm_generate_bropbuild(llm, name=name, pkgbuild_text=pkgbuild_text, depends=depends)
    except Exception as e:
        error(f"LLM 生成构建脚本失败：{e}")
        return
    (workdir / BROPBUILD).write_text(bropbuild, encoding="utf-8")

    # 5. 展示上游 + 风险提醒 + 确认闸门
    warn("提取将沿用 PKGBUILD 的 source 与校验和（这部分可能本身被污染），请务必核对上游是否可信")
    detail(f"构建脚本：{workdir / BROPBUILD}")
    warn("脱离 AUR 后，更新走 .BROPUPDATE 直查上游；若上游源日后失效，需重新 `bropp adsearch` 查看可用提取包")

    if not confirm("确认提取并安装？"):
        warn("已取消")
        return

    # 6. makepkg 构建 + 安装
    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    rc = run_live(["makepkg", "-p", BROPBUILD, "-si"], cwd=workdir, timeout=build_timeout)
    if rc != 0:
        error(f"makepkg 失败（返回码 {rc}）")
        return

    # 7. 记状态库（source=built，备注标注来自 aur-extract）
    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.BUILT,
            version=target.version or "",
            notes="AUR 提取（aur-extract）：从 PKGBUILD 提取上游 source 自己构建，脱离原 AUR 仓库",
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    phase(f"已安装 {name}")
    detail("已写入状态库（来源：built，经 AUR 提取）")
