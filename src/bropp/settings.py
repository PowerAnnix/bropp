"""Central config schema: the single source of truth for all configurable items.

Each Setting carries a default value, type, help text (i18n key), and tier
(normal/advanced/danger). config.py uses this to generate defaults, validate,
and produce a sample config.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass

from .i18n import T

TIER_NORMAL = "normal"
TIER_ADVANCED = "advanced"
TIER_DANGER = "danger"

# Default mapping of pacman-style flags -> subcommand (dangerous: changing it
# breaks command dispatch).
# Principle: however it is used in pacman/paru, it must be used identically in
# bropp (semantics preserved); bropp-specific mappings must not break the
# original semantics. `-U` installs a local file (pacman packages pass through,
# the rest go through adinstall conversion), `-Scc` clears the cache.
DEFAULT_FLAG_MAP = {
    "-Syu": "update",
    "-Suy": "update",
    "-Ss": "search",
    "-S": "install",
    "-Rs": "remove",
    "-R": "remove",
    "-Qm": "inventory",
    "-Qi": "status",
    "-Q": "status",
    "-U": "adinstall",
    "-Sc": "clean",
    "-Scc": "clean",
}

# OpenAI-compatible base_url for common LLM providers (used when
# `review.base_url` is empty, resolved by provider). Centralized in settings.py
# (rather than scattered in llm.py) to honor "single source of truth for all
# configurables"; users can still override any provider via `review.base_url`.
PROVIDER_BASE_URLS = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "moonshot": "https://api.moonshot.cn/v1",
    "ollama": "http://localhost:11434/v1",
}


@dataclass(frozen=True)
class Setting:
    key: str
    default: object
    type: str
    help: str
    tier: str = TIER_NORMAL


SETTINGS: list[Setting] = [
    # ── top level: language / confirm (first seen, most common) ──
    Setting("language", "zh", "str", "setting.language"),
    Setting("confirm", True, "bool", "setting.confirm"),
    # ── network (almost always changed in China: AUR / LLM / GitHub need proxy) ──
    Setting("network.proxy", "", "str", "setting.network_proxy"),
    Setting("network.timeout", 15.0, "float", "setting.network_timeout"),
    # ── LLM (AI review core; provider/model/key first) ──
    Setting("review.provider", "", "str", "setting.review_provider"),
    Setting("review.model", "", "str", "setting.review_model"),
    Setting("review.api_key_env", "", "str", "setting.review_api_key_env"),
    Setting("review.base_url", "", "str", "setting.review_base_url", TIER_ADVANCED),
    Setting("review.timeout", 120.0, "float", "setting.review_timeout"),
    Setting("review.temperature", 0.0, "float", "setting.review_temperature", TIER_ADVANCED),
    Setting("review.max_tokens", 0, "int", "setting.review_max_tokens", TIER_ADVANCED),
    # ── channels (enable/disable sources + priority) ──
    Setting("sources.official", True, "bool", "setting.sources_official"),
    Setting("sources.flatpak", True, "bool", "setting.sources_flatpak"),
    Setting("sources.aur", True, "bool", "setting.sources_aur"),
    Setting(
        "sources.channel_priority",
        ["official", "flatpak", "aur"],
        "list",
        "setting.channel_priority",
        TIER_ADVANCED,
    ),
    Setting(
        "sources.blocked_sources",
        [],
        "list",
        "setting.blocked_sources",
        TIER_DANGER,
    ),
    # ── display preferences (light, common) ──
    Setting("ui.search_max_rows", 50, "int", "setting.search_max_rows"),
    Setting(
        "ui.search_sort",
        "relevance",
        "str",
        "setting.search_sort",
    ),
    # ── search (built-in meta-search engine config) ──
    Setting(
        "search.baidu_api_key_env",
        "",
        "str",
        "setting.baidu_api_key_env",
        TIER_NORMAL,
    ),
    # ── score thresholds (advanced) ──
    Setting(
        "score.recommend_min",
        75,
        "int",
        "setting.recommend_min",
        TIER_ADVANCED,
    ),
    Setting(
        "score.caution_min",
        45,
        "int",
        "setting.caution_min",
        TIER_ADVANCED,
    ),
    # ── build (adinstall, advanced, niche) ──
    Setting("build.max_retries", 3, "int", "setting.max_retries"),
    Setting("build.aur_git_base", "https://aur.archlinux.org", "str", "setting.aur_git_base", TIER_ADVANCED),
    Setting("build.timeout", 1800.0, "float", "setting.build_timeout", TIER_ADVANCED),
    Setting(
        "build.git_depth",
        1,
        "int",
        "setting.git_depth",
        TIER_ADVANCED,
    ),
    Setting(
        "build.download_max_bytes",
        536_870_912,  # 512MB: source/binary installers are often large; relax adinstall download cap separately
        "int",
        "setting.download_max_bytes",
        TIER_ADVANCED,
    ),
    # ── wine (Windows apps installed via wine) ──
    Setting(
        "wine.dpi_scale",
        96,
        "int",
        "setting.wine_dpi_scale",
        TIER_NORMAL,
    ),
    Setting(
        "wine.arch",
        "win64",
        "str",
        "setting.wine_arch",
        TIER_ADVANCED,
    ),
    Setting(
        "wine.timeout",
        600,
        "int",
        "setting.wine_timeout",
        TIER_ADVANCED,
    ),
    Setting(
        "appimage.dir",
        "~/.local/bin",
        "str",
        "setting.appimage_dir",
        TIER_ADVANCED,
    ),
    # ── agent reconnaissance (advanced + dangerous) ──
    Setting("agent.max_steps", 8, "int", "setting.agent_max_steps", TIER_ADVANCED),
    Setting("agent.fetch_max_bytes", 500_000, "int", "setting.agent_fetch_max_bytes", TIER_ADVANCED),
    Setting("agent.download_max_bytes", 50_000_000, "int", "setting.agent_download_max_bytes", TIER_ADVANCED),
    Setting(
        "agent.allow_private_urls",
        False,
        "bool",
        "setting.allow_private_urls",
        TIER_DANGER,
    ),
    # ── flag mapping (most dangerous, at the bottom) ──
    Setting(
        "cli.flag_map",
        DEFAULT_FLAG_MAP,
        "dict",
        "setting.flag_map",
        TIER_DANGER,
    ),
]


def defaults() -> dict:
    """Generate nested default config from the schema (deep-copied to avoid shared mutables)."""
    cfg: dict = {}
    for s in SETTINGS:
        node = cfg
        parts = s.key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = copy.deepcopy(s.default)
    return cfg


def get_setting(key: str) -> Setting | None:
    """Look up a Setting by dot-separated path."""
    for s in SETTINGS:
        if s.key == key:
            return s
    return None


def _toml_value(v: object) -> str:
    """Convert a Python value to a TOML literal."""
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
            # distinguish "group" from "dict value": a Setting whose own type is
            # dict (e.g. cli.flag_map) should be emitted inline as `key = { ... }`,
            # not expanded into a [cli.flag_map] subsection.
            if s is not None and s.type == "dict":
                lines.append(f"# {T(s.help)}（{T('setting.tier_label')}：{s.tier}）")
                lines.append(f"{key} = {_toml_value(value)}")
                lines.append("")
                continue
            if s:
                lines.append(f"# {T(s.help)}（{T('setting.tier_label')}：{s.tier}）")
            # add a group title before a top-level group for navigation
            # (bare top-level keys language/confirm are not in this branch)
            if not prefix:
                title = GROUP_TITLES.get(key)
                if title:
                    lines.append(f"# ── {T(title)} ──")
            lines.append(f"[{full}]")
            _emit(lines, value, full)
        else:
            s = get_setting(full)
            if s:
                lines.append(f"# {T(s.help)}（{T('setting.tier_label')}：{s.tier}）")
            lines.append(f"{key} = {_toml_value(value)}")
            lines.append("")


# Top-level group titles (i18n keys), ordered to match SETTINGS so that
# `config --dump` groups config by "common → advanced → dangerous" to help users
# quickly find what to change. The key is the first segment of the dot path; the
# group comment only applies to bare top-level keys (language/confirm); other
# group titles are placed before the [section] by GROUP_TITLES below.
GROUP_TITLES: dict[str, str] = {
    "network": "group.network",
    "review": "group.review",
    "sources": "group.sources",
    "ui": "group.ui",
    "search": "group.search",
    "score": "group.score",
    "build": "group.build",
    "wine": "group.wine",
    "appimage": "group.appimage",
    "agent": "group.agent",
    "cli": "group.cli",
}


def sample_toml() -> str:
    """Generate a commented sample config (each item's help + tier + group title)."""
    lines = [
        f"# {T('setting.sample_header1')}",
        f"# {T('setting.sample_header2')}",
        f"# {T('setting.sample_header3')}",
        "",
    ]
    _emit(lines, defaults(), "")
    return "\n".join(lines)
