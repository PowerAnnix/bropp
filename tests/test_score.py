from bropp.models import Suggestion, Verdict
from bropp.review.base import ReviewResult
from bropp.score import compute_score, compute_score_from_config, suggestion_label


def _review(verdict):
    return ReviewResult(verdict, 0.8, "test")


def test_healthy_popular_package_recommend():
    score = compute_score([], {"votes": 100, "popularity": 5.0}, _review(Verdict.SAFE))
    assert score.suggestion is Suggestion.RECOMMEND
    assert score.score == 100  # 封顶


def test_orphan_zero_votes_caution():
    findings = [
        {"severity": "medium", "message": "孤儿包（无维护者）"},
        {"severity": "medium", "message": "0 票，低人气，需警惕"},
    ]
    score = compute_score(findings, {"votes": 0}, _review(Verdict.UNKNOWN))
    assert score.score == 70
    assert score.suggestion is Suggestion.CAUTION


def test_dangerous_package_avoid():
    findings = [
        {"severity": "high", "message": "curl | sh 远程执行"},
        {"severity": "medium", "message": "孤儿包（无维护者）"},
    ]
    score = compute_score(findings, {"votes": 0}, _review(Verdict.SUSPICIOUS))
    assert score.score == 25
    assert score.suggestion is Suggestion.AVOID


def test_score_clamped_to_range():
    findings = [{"severity": "high", "message": f"x{i}"} for i in range(10)]
    score = compute_score(findings, {"votes": 0}, _review(Verdict.SUSPICIOUS))
    assert 0 <= score.score <= 100


def test_ai_unknown_has_no_delta():
    score = compute_score([], {"votes": 100, "popularity": 5.0}, _review(Verdict.UNKNOWN))
    assert score.score == 100


def test_ai_safe_has_no_delta():
    # AI 说"安全"不涨分（只做减分器，见 score.py docstring）
    score = compute_score([], {"votes": 100, "popularity": 5.0}, _review(Verdict.SAFE))
    assert score.score == 100


def test_ai_suspicious_subtracts():
    score = compute_score([], {"votes": 100, "popularity": 5.0}, _review(Verdict.SUSPICIOUS))
    assert score.score == 100 - 30 + 10 + 5


def test_no_review_no_ai_bonus():
    score = compute_score([], {"votes": 100, "popularity": 5.0}, None)
    assert score.score == 100


def test_recommend_lower_bound():
    findings = [
        {"severity": "medium", "message": "m"},
        {"severity": "low", "message": "l1"},
        {"severity": "low", "message": "l2"},
    ]
    score = compute_score(findings, {"votes": 0}, _review(Verdict.UNKNOWN))
    assert score.score == 75
    assert score.suggestion is Suggestion.RECOMMEND


def test_caution_lower_bound():
    findings = [
        {"severity": "high", "message": "h"},
        {"severity": "medium", "message": "m"},
        {"severity": "low", "message": "l1"},
        {"severity": "low", "message": "l2"},
    ]
    score = compute_score(findings, {"votes": 0}, _review(Verdict.UNKNOWN))
    assert score.score == 45
    assert score.suggestion is Suggestion.CAUTION


def test_reasons_recorded():
    score = compute_score(
        [{"severity": "high", "message": "bad thing"}],
        {"votes": 100},
        _review(Verdict.SUSPICIOUS),
    )
    assert any("bad thing" in r for r in score.reasons)
    assert any("票" in r for r in score.reasons)
    assert any("可疑" in r for r in score.reasons)


def test_suggestion_label():
    assert suggestion_label(Suggestion.RECOMMEND) == "推荐"
    assert suggestion_label(Suggestion.CAUTION) == "谨慎"
    assert suggestion_label(Suggestion.AVOID) == "不建议"


def test_custom_thresholds():
    findings = [
        {"severity": "medium", "message": "m1"},
        {"severity": "medium", "message": "m2"},
    ]
    score_default = compute_score(findings, {"votes": 0}, _review(Verdict.UNKNOWN))
    assert score_default.score == 70
    assert score_default.suggestion is Suggestion.CAUTION

    score_custom = compute_score(
        findings, {"votes": 0}, _review(Verdict.UNKNOWN), caution_min=75
    )
    assert score_custom.score == 70
    assert score_custom.suggestion is Suggestion.AVOID


def test_compute_score_from_config_thresholds():
    findings = [
        {"severity": "medium", "message": "m1"},
        {"severity": "medium", "message": "m2"},
    ]
    cfg = {"score": {"recommend_min": 75, "caution_min": 75}}
    s = compute_score_from_config(findings, {"votes": 0}, _review(Verdict.UNKNOWN), cfg)
    assert s.suggestion is Suggestion.AVOID
