"""AUR 综合评分：整合确定性检查 + 元数据信号 + AI 审查，产出综合信任分与建议等级。

评分原则（可预测 > 花哨）：
- 基准 100 分；
- 确定性检查 / 元数据 findings 按 severity 减分（high/-30、medium/-15、low/-5）；
- 人气（votes / popularity）适度加分；
- AI 审查结论**只做减分**（suspicious/-30），safe/unknown 不变——AI 说"安全"
  不代表可信（有误报、也有提示注入风险），不能靠它加分，只能靠它报红旗；
- 综合分映射到建议等级：recommend（推荐）/ caution（谨慎）/ avoid（不建议）。

评分是"给用户有依据的建议"，不是替用户做主——最终动作仍由用户确认。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Suggestion, Verdict

# findings severity → 减分
_SEVERITY_PENALTY = {"high": 30, "medium": 15, "low": 5, "info": 0}

# 人气加分（votes / popularity）
_VOTES_BONUS = ((50, 10), (10, 5))       # 票数阈值 → 加分
_POPULARITY_BONUS = ((2.0, 5), (0.5, 3))  # 热度阈值 → 加分

# AI 审查结论 → 加减分（只减不加：safe/unknown 均为 0，见模块 docstring）
_AI_BONUS = {
    Verdict.SAFE: 0,
    Verdict.SUSPICIOUS: -30,
    Verdict.UNKNOWN: 0,
}

# 建议等级阈值（闭区间，默认值；可通过配置 score.recommend_min / score.caution_min 调整）
DEFAULT_RECOMMEND_MIN = 75
DEFAULT_CAUTION_MIN = 45

_SUGGESTION_LABEL = {
    Suggestion.RECOMMEND: "推荐",
    Suggestion.CAUTION: "谨慎",
    Suggestion.AVOID: "不建议",
}

_SUGGESTION_LABEL_EN = {
    Suggestion.RECOMMEND: "Recommended",
    Suggestion.CAUTION: "Warning",
    Suggestion.AVOID: "Dangerous",
}


def suggestion_label(s: Suggestion) -> str:
    """建议等级的中文标签。"""
    return _SUGGESTION_LABEL.get(s, s.value)


def suggestion_label_en(s: Suggestion) -> str:
    """建议等级的英文标签（搜索列表用）。"""
    return _SUGGESTION_LABEL_EN.get(s, s.value)


@dataclass
class ScoreResult:
    """一次综合评分的结果。"""

    score: int                        # 0-100
    suggestion: Suggestion             # 建议等级
    reasons: list[str] = field(default_factory=list)  # 关键加减分理由


def compute_score(
    findings: list[dict],
    info: dict | None,
    review=None,
    recommend_min: int = DEFAULT_RECOMMEND_MIN,
    caution_min: int = DEFAULT_CAUTION_MIN,
) -> ScoreResult:
    """把三层信号合成综合信任分与建议等级（纯函数，便于测试）。

    参数：
    - findings：checks.run_all 的产出，[{"severity", "message"}, ...]
    - info：AUR 元数据（含 votes/popularity 等）
    - review：ReviewResult 或 None（AI 审查结论，可能未配置）
    - recommend_min / caution_min：建议等级分界（可由配置覆盖）
    """
    score = 100
    reasons: list[str] = []

    # 1. 确定性检查 + 元数据 findings 减分
    for f in findings or []:
        sev = f.get("severity", "info")
        penalty = _SEVERITY_PENALTY.get(sev, 0)
        if penalty:
            score -= penalty
            reasons.append(f"[-{penalty}] {f.get('message', '')}")

    info = info or {}
    votes = int(info.get("votes") or 0)
    popularity = float(info.get("popularity") or 0.0)

    # 2. 人气加分
    for threshold, bonus in _VOTES_BONUS:
        if votes >= threshold:
            score += bonus
            reasons.append(f"[+{bonus}] {votes} 票")
            break
    for threshold, bonus in _POPULARITY_BONUS:
        if popularity >= threshold:
            score += bonus
            reasons.append(f"[+{bonus}] 热度 {popularity:.1f}")
            break

    # 3. AI 审查结论（只减分：suspicious 才动分，safe/unknown 不变）
    if review is not None:
        delta = _AI_BONUS.get(review.verdict, 0)
        if delta < 0:
            score += delta
            reasons.append(f"[{delta}] AI 审查：可疑")

    score = max(0, min(100, score))

    if score >= recommend_min:
        suggestion = Suggestion.RECOMMEND
    elif score >= caution_min:
        suggestion = Suggestion.CAUTION
    else:
        suggestion = Suggestion.AVOID

    return ScoreResult(score=score, suggestion=suggestion, reasons=reasons)


def compute_score_from_config(
    findings: list[dict],
    info: dict | None,
    review=None,
    cfg: dict | None = None,
) -> ScoreResult:
    """从配置读阈值并评分（命令层便捷入口）。"""
    from .config import load

    cfg = cfg if cfg is not None else load()
    s = cfg.get("score") or {}
    return compute_score(
        findings,
        info,
        review,
        recommend_min=int(s.get("recommend_min", DEFAULT_RECOMMEND_MIN)),
        caution_min=int(s.get("caution_min", DEFAULT_CAUTION_MIN)),
    )
