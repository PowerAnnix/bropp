"""AI review layer: pluggable Reviewer interface.

Only gives suggestions, never executes. Concrete implementations (like direct) are responsible for calling AI,
and bropp receives a structured conclusion (verdict + confidence + summary).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..models import Verdict


@dataclass
class ReviewResult:
    """The result of one review."""

    verdict: Verdict
    confidence: float  # 0.0 ~ 1.0
    summary: str       # human-readable conclusion
    raw: str = ""      # raw AI output, kept for troubleshooting


class Reviewer(ABC):
    """Unified reviewer interface."""

    @abstractmethod
    def review(self, *, name: str, content: str, diff: str = "") -> ReviewResult:
        """Review a package's content (PKGBUILD / install script) and return the conclusion.

        Arguments:
        - name: package name
        - content: the full content to review this time (e.g. PKGBUILD text)
        - diff: the diff from the previous review (optional)
        """
