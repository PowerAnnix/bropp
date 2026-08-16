"""核心数据类型。

状态库与各模块之间传递的"语言"，都定义在这里。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Source(str, Enum):
    """包的来源（安装渠道 / 获取方式）。"""

    OFFICIAL = "official"     # 官方仓库（pacman）
    FLATPAK = "flatpak"       # Flatpak / Flathub
    AUR = "aur"               # AUR
    CONVERTED = "converted"   # 从 deb / npm 等转换而来
    BUILT = "built"           # 下载源码编译
    WINE = "wine"             # Windows 应用经 wine 安装
    APPIMAGE = "appimage"     # AppImage 单文件可执行（直接部署）

    @property
    def tag(self) -> str:
        """用户可见的级别标签。"""
        return _TAG[self]


class Platform(str, Enum):
    """adsearch 判定的构建类型（安装目标的 platform 字段）。"""

    CONVERT_DEB = "convert-deb"    # deb 包 → Arch
    CONVERT_NPM = "convert-npm"    # npm 包 → Arch
    BUILD_SOURCE = "build-source"  # 源码编译
    WINE = "wine"                  # Windows 应用经 wine
    AUR_EXTRACT = "aur-extract"    # 提取 AUR PKGBUILD 后自己构建
    APPIMAGE = "appimage"          # AppImage 单文件可执行


# 来源 → 级别标签（[pool] 同时对应官方仓库和 Flatpak）
_TAG = {
    Source.OFFICIAL: "[pool]",
    Source.FLATPAK: "[pool]",
    Source.AUR: "[AUR]",
    Source.CONVERTED: "[converted]",
    Source.BUILT: "[built]",
    Source.WINE: "[wine]",
    Source.APPIMAGE: "[appimage]",
}


class Verdict(str, Enum):
    """审查结论。"""

    SAFE = "safe"
    SUSPICIOUS = "suspicious"
    UNKNOWN = "unknown"


class Suggestion(str, Enum):
    """安装建议等级（由综合评分映射而来）。"""

    RECOMMEND = "recommend"  # 推荐
    CAUTION = "caution"      # 谨慎
    AVOID = "avoid"          # 不建议


@dataclass
class PackageRecord:
    """状态库里的一条包记录。"""

    name: str
    source: Source
    version: str = ""
    verdict: Verdict = Verdict.UNKNOWN
    source_hash: str = ""       # 审查时的源码/PKGBUILD 指纹，用于判断"变没变"
    source_snapshot: dict = field(default_factory=dict)  # PKGBUILD 的 source/*sums 快照（parse_arrays 产出），供 update 做字段级 diff
    last_reviewed_at: str = ""  # 上次审查时间
    notes: str = ""             # 审查摘要 / 备注
    score: int | None = None              # 综合信任分 0-100；None 表示未评分
    suggestion: Suggestion | None = None  # 安装建议等级
    review_history: list[dict] = field(default_factory=list)  # 历史审查结论（时间正序），report 展示

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "source": self.source.value,
            "version": self.version,
            "verdict": self.verdict.value,
            "source_hash": self.source_hash,
            "source_snapshot": self.source_snapshot,
            "last_reviewed_at": self.last_reviewed_at,
            "notes": self.notes,
            "score": self.score,
            "suggestion": self.suggestion.value if self.suggestion else None,
            "review_history": self.review_history,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PackageRecord":
        suggestion = d.get("suggestion")
        return cls(
            name=d["name"],
            source=Source(d["source"]),
            version=d.get("version", ""),
            verdict=Verdict(d.get("verdict", "unknown")),
            source_hash=d.get("source_hash", ""),
            source_snapshot=d.get("source_snapshot") or {},
            last_reviewed_at=d.get("last_reviewed_at", ""),
            notes=d.get("notes", ""),
            score=d.get("score"),
            suggestion=Suggestion(suggestion) if suggestion else None,
            review_history=list(d.get("review_history") or []),
        )


def review_entry(at: str, verdict: Verdict, score: int | None, summary: str) -> dict:
    """构造一条审查历史记录（供 install/update 追加、report 展示）。"""
    return {"at": at, "verdict": verdict.value, "score": score, "summary": summary}


@dataclass
class InstallTarget:
    """adsearch 产出的安装目标文档：一个待安装软件的关键信息。

    落盘到缓存目录，可人工编辑、可重跑，是 adsearch ↔ adinstall 的契约。
    """

    name: str
    platform: Platform
    upstream: str = ""            # 官网地址
    asset_url: str = ""           # 下载/源码直链（或本地路径）
    source_url: str = ""          # 原始下载地址（网络直链下载前的 URL，供 .BROPUPDATE 生成；本地文件则为空）
    version: str = ""             # 版本
    deps_hint: list[str] = field(default_factory=list)  # 依赖提示
    update_strategy: str = ""     # 更新策略描述

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "platform": self.platform.value,
            "upstream": self.upstream,
            "asset_url": self.asset_url,
            "source_url": self.source_url,
            "version": self.version,
            "deps_hint": self.deps_hint,
            "update_strategy": self.update_strategy,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "InstallTarget":
        return cls(
            name=d.get("name", ""),
            platform=Platform(d.get("platform", "build-source")),
            upstream=d.get("upstream", ""),
            asset_url=d.get("asset_url", ""),
            source_url=d.get("source_url", ""),
            version=d.get("version", ""),
            deps_hint=list(d.get("deps_hint") or []),
            update_strategy=d.get("update_strategy", ""),
        )
