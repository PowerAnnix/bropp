"""AI 审查层：可插拔的 Reviewer 接口。

只出建议、绝不执行。具体实现（如 direct）负责调用 AI，
bropp 拿到的是结构化的结论（verdict + confidence + summary）。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..models import Verdict


@dataclass
class ReviewResult:
    """一次审查的结果。"""

    verdict: Verdict
    confidence: float  # 0.0 ~ 1.0
    summary: str       # 人话结论
    raw: str = ""      # AI 原始输出，留作排查


class Reviewer(ABC):
    """审查器统一接口。"""

    @abstractmethod
    def review(self, *, name: str, content: str, diff: str = "") -> ReviewResult:
        """审查一个包的内容（PKGBUILD / 安装脚本），返回结论。

        参数：
        - name：包名
        - content：本次要审查的完整内容（如 PKGBUILD 文本）
        - diff：与上次的差异（可选）
        """
