"""AUR aggregate scoring: combine deterministic checks + metadata signals + AI review
into an overall trust score and a suggestion level.

Scoring principles (predictable over fancy):
- Baseline of 100 points;
- deterministic-check / metadata findings deduct by severity (high/-30, medium/-15, low/-5);
- popularity (votes / popularity) adds a modest bonus;
- the AI review verdict **only deducts** (suspicious/-30), safe/unknown leave the score
  unchanged — an AI "safe" verdict is not trustworthy (both false positives and prompt
  injection risks exist), so it can never add points, only raise a red flag;
- the aggregate score maps to a suggestion level: recommend / caution / avoid.

The score is "an evidence-based suggestion for the user", not a decision made on the
user's behalf — the final action is always confirmed by the user.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Suggestion, Verdict
from .i18n import T

# findings severity -> deduction
_SEVERITY_PENALTY = {"high": 30, "medium": 15, "low": 5, "info": 0}

# popularity bonus (votes / popularity)
_VOTES_BONUS = ((50, 10), (10, 5))        # vote threshold -> bonus
_POPULARITY_BONUS = ((2.0, 5), (0.5, 3))  # popularity threshold -> bonus

# AI review verdict -> delta (deduct only: safe/unknown are both 0, see module docstring)
_AI_BONUS = {
    Verdict.SAFE: 0,
    Verdict.SUSPICIOUS: -30,
    Verdict.UNKNOWN: 0,
}

# suggestion-level thresholds (inclusive; defaults, overridable via
# config score.recommend_min / score.caution_min)
DEFAULT_RECOMMEND_MIN = 75
DEFAULT_CAUTION_MIN = 45

_SUGGESTION_LABEL = {
    Suggestion.RECOMMEND: "推荐",
    Suggestion.CAUTION: "谨慎",
    Suggestion.AVOID: "不建议",
}


def suggestion_label(s: Suggestion) -> str:
    """Chinese label of a suggestion level.

    Kept for backward compatibility and tests (test_score.py asserts the Chinese
    labels). The i18n-aware path goes through ``i18n.T("suggestion.<value>")``
    in render.py instead.
    """
    return _SUGGESTION_LABEL.get(s, s.value)


@dataclass
class ScoreResult:
    """The result of one aggregate scoring run."""

    score: int                        # 0-100
    suggestion: Suggestion             # suggestion level
    reasons: list[str] = field(default_factory=list)  # key score deltas


def compute_score(
    findings: list[dict],
    info: dict | None,
    review=None,
    recommend_min: int = DEFAULT_RECOMMEND_MIN,
    caution_min: int = DEFAULT_CAUTION_MIN,
) -> ScoreResult:
    """Fuse three signal layers into an overall trust score and suggestion level
    (pure function, easy to test).

    Args:
        findings: output of checks.run_all, [{"severity", "message"}, ...]
        info: AUR metadata (contains votes/popularity etc.)
        review: ReviewResult or None (AI review verdict, may be unconfigured)
        recommend_min / caution_min: suggestion-level cutoffs (config-overridable)
    """
    score = 100
    reasons: list[str] = []

    # 1. deterministic checks + metadata findings deduct
    for f in findings or []:
        sev = f.get("severity", "info")
        penalty = _SEVERITY_PENALTY.get(sev, 0)
        if penalty:
            score -= penalty
            reasons.append(f"[-{penalty}] {f.get('message', '')}")

    info = info or {}
    votes = int(info.get("votes") or 0)
    popularity = float(info.get("popularity") or 0.0)

    # 2. popularity bonus
    for threshold, bonus in _VOTES_BONUS:
        if votes >= threshold:
            score += bonus
            reasons.append(T("score.votes_bonus", bonus=bonus, votes=votes))
            break
    for threshold, bonus in _POPULARITY_BONUS:
        if popularity >= threshold:
            score += bonus
            reasons.append(T("score.popularity_bonus", bonus=bonus, popularity=popularity))
            break

    # 3. AI review verdict (deduct only: only suspicious moves the score)
    if review is not None:
        delta = _AI_BONUS.get(review.verdict, 0)
        if delta < 0:
            score += delta
            reasons.append(T("score.ai_suspicious", delta=delta))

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
    """Read thresholds from config and score (command-layer convenience entry)."""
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
