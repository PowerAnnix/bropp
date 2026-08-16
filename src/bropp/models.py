"""Core data types.

The "language" passed between the state store and each module is defined here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Source(str, Enum):
    """Package source (install channel / acquisition method)."""

    OFFICIAL = "official"     # official repository (pacman)
    FLATPAK = "flatpak"       # Flatpak / Flathub
    AUR = "aur"               # AUR
    CONVERTED = "converted"   # converted from deb / npm etc.
    BUILT = "built"           # compiled from downloaded source
    WINE = "wine"             # Windows app installed via wine
    APPIMAGE = "appimage"     # AppImage single-file executable (directly deployed)

    @property
    def tag(self) -> str:
        """User-visible level tag."""
        return _TAG[self]


class Platform(str, Enum):
    """Build type determined by adsearch (the platform field of an install target)."""

    CONVERT_DEB = "convert-deb"    # deb package -> Arch
    CONVERT_NPM = "convert-npm"    # npm package -> Arch
    BUILD_SOURCE = "build-source"  # compile from source
    WINE = "wine"                  # Windows app via wine
    AUR_EXTRACT = "aur-extract"    # extract AUR PKGBUILD then build ourselves
    APPIMAGE = "appimage"          # AppImage single-file executable


# source -> level tag ([pool] covers both official repo and Flatpak)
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
    """Review verdict."""

    SAFE = "safe"
    SUSPICIOUS = "suspicious"
    UNKNOWN = "unknown"


class Suggestion(str, Enum):
    """Install suggestion level (mapped from the aggregate score)."""

    RECOMMEND = "recommend"  # recommend
    CAUTION = "caution"      # caution
    AVOID = "avoid"          # avoid


@dataclass
class PackageRecord:
    """A single package record in the state store."""

    name: str
    source: Source
    version: str = ""
    verdict: Verdict = Verdict.UNKNOWN
    source_hash: str = ""       # fingerprint of source/PKGBUILD at review time, used to detect "changed or not"
    source_snapshot: dict = field(default_factory=dict)  # snapshot of PKGBUILD source/*sums (from parse_arrays), for update field-level diff
    last_reviewed_at: str = ""  # last review timestamp
    notes: str = ""             # review summary / notes
    score: int | None = None              # aggregate trust score 0-100; None means not scored
    suggestion: Suggestion | None = None  # install suggestion level
    review_history: list[dict] = field(default_factory=list)  # review history (chronological), shown by report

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
    """Build a review history entry (appended by install/update, shown by report)."""
    return {"at": at, "verdict": verdict.value, "score": score, "summary": summary}


@dataclass
class InstallTarget:
    """The install target document produced by adsearch: key info of software to install.

    Persisted to the cache directory, human-editable and re-runnable; it is the
    contract between adsearch and adinstall.
    """

    name: str
    platform: Platform
    upstream: str = ""            # official website URL
    asset_url: str = ""           # download/source direct link (or local path)
    source_url: str = ""          # original download URL (before network download; for .BROPUPDATE; empty for local files)
    version: str = ""             # version
    deps_hint: list[str] = field(default_factory=list)  # dependency hints
    update_strategy: str = ""     # update strategy description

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
