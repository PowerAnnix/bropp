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
from ..skills import load as load_skill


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
    """构造 agent 侦察的 system prompt（模板来自 skills/adsearch_recon.md）。"""
    known_text = json.dumps(KNOWN_SOURCES, ensure_ascii=False, indent=2)
    template = load_skill("adsearch_recon")
    return template.replace("{{QUERY}}", query).replace("{{KNOWN_SOURCES}}", known_text)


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
    # 下一步提示：有直链（asset_url 非空）可直接 adinstall 下载+装；无直链引导用户自行下载本地文件
    if target.asset_url:
        detail(f"下一步：`bropp adinstall {target.name}`（将自动下载并安装）")
    else:
        detail(f"下一步：去官网下载得到本地文件后 `bropp adinstall /path/to/文件`")
