"""集中配置 schema：所有可配置项的单一事实来源。

每个 Setting 含默认值、类型、说明、档位（normal/advanced/danger）。
config.py 据此生成默认配置、校验、生成示例配置。
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass

TIER_NORMAL = "normal"
TIER_ADVANCED = "advanced"
TIER_DANGER = "danger"

# pacman 风格 flag → 子命令 的默认映射（危险项：改坏会导致命令错乱）
DEFAULT_FLAG_MAP = {
    "-Syu": "update",
    "-Suy": "update",
    "-Ss": "search",
    "-S": "install",
    "-Rs": "remove",
    "-R": "remove",
    "-Qm": "inventory",
    "-Qi": "status",
}


@dataclass(frozen=True)
class Setting:
    key: str
    default: object
    type: str
    help: str
    tier: str = TIER_NORMAL


SETTINGS: list[Setting] = [
    Setting("language", "zh", "str", "报告语言：zh / en"),
    Setting("confirm", True, "bool", "是否每次执行前人工确认"),
    Setting(
        "channel_priority",
        ["official", "flatpak", "aur"],
        "list",
        "渠道优先级（决定 search/install 的尝试顺序）",
        TIER_ADVANCED,
    ),
    Setting("sources.official", True, "bool", "启用官方仓库渠道"),
    Setting("sources.flatpak", True, "bool", "启用 Flatpak 渠道"),
    Setting("sources.aur", True, "bool", "启用 AUR 渠道"),
    Setting("network.proxy", "", "str", "网络代理，如 http://127.0.0.1:7890；留空不启用"),
    Setting("network.timeout", 15.0, "float", "通用网络超时（秒），用于 AUR/Flatpak 等"),
    Setting("review.provider", "", "str", "LLM provider：deepseek/openai/groq/moonshot/ollama"),
    Setting("review.model", "", "str", "模型名，如 deepseek-chat"),
    Setting("review.base_url", "", "str", "OpenAI 兼容接口地址；留空按 provider 取默认", TIER_ADVANCED),
    Setting("review.api_key_env", "", "str", "从哪个环境变量读 API key"),
    Setting("review.timeout", 120.0, "float", "LLM 请求超时（秒）"),
    Setting("review.temperature", 0.0, "float", "LLM 生成温度（审查建议低）", TIER_ADVANCED),
    Setting("review.max_tokens", 0, "int", "LLM 最大生成 token 数；0 = 不限制", TIER_ADVANCED),
    Setting("ui.search_max_rows", 50, "int", "搜索每渠道最多显示条数"),
    Setting(
        "ui.search_sort",
        "relevance",
        "str",
        "搜索排序：relevance=相关度排序，alphabetical=字母序",
    ),
    Setting(
        "score.recommend_min",
        75,
        "int",
        "综合评分 ≥ 此值建议「推荐」",
        TIER_ADVANCED,
    ),
    Setting(
        "score.caution_min",
        45,
        "int",
        "综合评分 ≥ 此值「谨慎」，低于此值「不建议」",
        TIER_ADVANCED,
    ),
    Setting("agent.max_steps", 8, "int", "有界 agent 的最大步数", TIER_ADVANCED),
    Setting("agent.fetch_max_bytes", 500_000, "int", "web_fetch 单次最大读取字节数（防超大页面拖垮内存）", TIER_ADVANCED),
    Setting("agent.download_max_bytes", 50_000_000, "int", "download 单次最大下载字节数（防撑爆磁盘）", TIER_ADVANCED),
    Setting(
        "agent.allow_private_urls",
        False,
        "bool",
        "是否允许 agent 访问内网/本机地址（默认禁止，防 SSRF）",
        TIER_DANGER,
    ),
    Setting("build.max_retries", 3, "int", "构建失败有界重试次数（adinstall）"),
    Setting("build.aur_git_base", "https://aur.archlinux.org", "str", "AUR git 仓库地址（可换镜像）", TIER_ADVANCED),
    Setting("build.timeout", 1800.0, "float", "构建超时（秒）", TIER_ADVANCED),
    Setting(
        "cli.flag_map",
        DEFAULT_FLAG_MAP,
        "dict",
        "pacman 风格 flag → 子命令映射（改坏会导致命令错乱）",
        TIER_DANGER,
    ),
]


def defaults() -> dict:
    """由 schema 生成嵌套默认配置（深拷贝，避免共享可变对象）。"""
    cfg: dict = {}
    for s in SETTINGS:
        node = cfg
        parts = s.key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = copy.deepcopy(s.default)
    return cfg


def get_setting(key: str) -> Setting | None:
    """按点分路径查 Setting。"""
    for s in SETTINGS:
        if s.key == key:
            return s
    return None


def _toml_value(v: object) -> str:
    """把 Python 值转成 TOML 字面量。"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return (
            "{ "
            + ", ".join(f"{json.dumps(k, ensure_ascii=False)} = {_toml_value(x)}" for k, x in v.items())
            + " }"
        )
    return str(v)


def _emit(lines: list[str], node: dict, prefix: str) -> None:
    for key, value in node.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            s = get_setting(full)
            if s:
                lines.append(f"# {s.help}（档位：{s.tier}）")
            lines.append(f"[{full}]")
            _emit(lines, value, full)
        else:
            s = get_setting(full)
            if s:
                lines.append(f"# {s.help}（档位：{s.tier}）")
            lines.append(f"{key} = {_toml_value(value)}")
            lines.append("")


def sample_toml() -> str:
    """生成带注释的示例配置（含每项说明与档位）。"""
    lines = [
        "# bropp 配置示例（`bropp config --dump` 生成，可复制到 ~/.config/bropp/config.toml）",
        "# 档位：normal=常规，advanced=高级，danger=危险（改前请三思）",
        "",
    ]
    _emit(lines, defaults(), "")
    return "\n".join(lines)
