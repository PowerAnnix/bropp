"""adsearch 命令：搜"Arch 里没有"的软件，产出安装目标文档。

流程：
1. 官方下载源模式库命中 → 直接用官方 API 拿直链；
2. 否则 agent 侦察（LLM + 白名单工具）找官网/直链、判断 platform；
3. 产出「安装目标文档」落盘到缓存目录（可人工编辑、可重跑）。

注意：确定性搜索（npm/GitHub/AUR）不在这里——Arch 生态内用 `bropp search`，
Arch 生态外的候选由 agent 侦察用 web_search 自行发现。
"""

from __future__ import annotations

import json

from ..agent import build_tools, parse_agent_output, run_agent
from ..config import load
from ..download_sources import KNOWN_SOURCES, fetch_info, match as match_known
from ..llm import llm_from_config
from ..models import InstallTarget, Platform
from ..paths import cache_home
from ..render import detail, error, phase, warn


def run(query: str) -> None:
    cfg = load()
    phase(f"adsearch：{query}")

    # 官方下载源模式库命中 → 直接拿直链
    known = match_known(query)
    if known:
        info = fetch_info(known)
        if info.get("asset_url"):
            detail(f"模式库命中：官方直链 {info['asset_url']}")
            _save_and_show(
                InstallTarget(
                    name=known.get("name", query),
                    platform=Platform(known.get("platform", "wine")),
                    upstream=known.get("upstream", ""),
                    asset_url=info.get("asset_url", ""),
                    version=info.get("version", ""),
                )
            )
            return

    # agent 侦察
    llm = llm_from_config(cfg)
    if llm is None:
        warn("未配置 LLM，跳过 agent 侦察；可先 `bropp config` 查看 [review] 配置")
        return
    target = _recon(query, llm, cfg)
    if target is None:
        error("agent 侦察未能产出安装目标")
        return
    _save_and_show(target)


def build_recon_prompt(query: str) -> str:
    """构造 agent 侦察的 system prompt。"""
    known_text = json.dumps(KNOWN_SOURCES, ensure_ascii=False, indent=2)
    return (
        f"你是 bropp 的安装侦察助手。用户想安装：{query}\n\n"
        "任务：给出该软件的**获取途径**（官网/仓库地址）与**安装方法建议**（platform）。\n"
        "asset_url 是可选字段，只在直链易得、路径单一时才填：官方 API、GitHub release、"
        "下载页静态直链。遇到动态 CDN / SPA 官网 / 需 JS 渲染的页面，**不要硬猜 asset_url**，"
        "留空字符串，只给 upstream 和 platform 建议——让用户自行下载后走 `adinstall 本地文件`。\n\n"
        "可用工具：\n"
        "- web_search(query)：搜网页\n"
        "- web_fetch(url)：抓网页/API 转纯文本\n"
        "- run_readonly(cmd)：只读命令（如 git ls-remote、pacman -Si）\n"
        "- download(url, dest)：下载文件到缓存（仅用于确认小文件，别下大文件）\n\n"
        f"已知官方下载源（若用户要装的是这些之一，直接 web_fetch 它的 api 拿直链）：\n{known_text}\n\n"
        "platform 取值（选一个）：\n"
        "- build-source：有源码（git/GitHub/tarball），编译安装\n"
        "- convert-deb：提供 .deb 包\n"
        "- convert-npm：是 npm 包\n"
        "- wine：Windows 应用（.exe），需 wine 运行\n\n"
        "步骤：web_search 找官网 → web_fetch 抓下载页/官方 API → 判断 platform → 输出 answer。\n\n"
        "最终 answer 必须是 JSON 字符串（不要 markdown 围栏），字段：\n"
        '{"name": 包名, "platform": 上述取值, "upstream": 官网地址, "asset_url": 直链（不确定就 ""）, '
        '"version": 版本（不确定就 ""）, "deps_hint": [依赖提示], "update_strategy": 更新策略}'
    )


def _recon(query: str, llm, cfg: dict) -> InstallTarget | None:
    """agent 侦察：多步搜索/抓取，产出 InstallTarget。"""
    tools = build_tools()
    system = build_recon_prompt(query)
    max_steps = int((cfg.get("agent") or {}).get("max_steps", 15))
    result = run_agent(llm, system, tools, max_steps=max_steps)
    if result.aborted:
        error(f"agent 侦察中止：{result.answer}")
        return None
    try:
        data = json.loads(result.answer)
    except json.JSONDecodeError:
        data = parse_agent_output(result.answer)
    if not isinstance(data, dict) or not data.get("name"):
        return None
    return InstallTarget.from_dict(data)


def _save_and_show(target: InstallTarget) -> None:
    """落盘安装目标文档到缓存，并展示。"""
    target_dir = cache_home() / "targets"
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{target.name}.json"
    path.write_text(
        json.dumps(target.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    phase("安装目标")
    detail(f"名称 {target.name}")
    detail(f"类型 {target.platform.value}")
    detail(f"官网 {target.upstream or '（未定）'}")
    detail(f"直链 {target.asset_url or '（未定）'}")
    detail(f"版本 {target.version or '（未定）'}")
    detail(f"依赖 {', '.join(target.deps_hint) if target.deps_hint else '（无）'}")
    detail(f"更新策略 {target.update_strategy or '（未定）'}")
    detail(f"已落盘 {path}")
    # 下一步提示：adinstall 当前只吃本地文件，网络直链下载尚未接通
    detail(f"下一步：下载得到本地文件后 `adinstall /path/to/文件`（当前 adinstall 仅支持本地文件）")
