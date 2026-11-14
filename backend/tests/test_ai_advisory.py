"""Synthetic checks for the advisory ML/rules distinction."""

from services import ai_score


def test_ai_result_marks_conflict_with_authoritative_rules(monkeypatch):
    monkeypatch.setattr(
        ai_score,
        "score_xgboost",
        lambda payload: {"recommendation": "APPROVE", "risk_tier": "STANDARD"},
    )

    result = ai_score.get_ai_score(
        {"uw_outcome": "DECLINED", "net_debit_points": 999},
        engine="xgboost",
    )

    assert result["rules_alignment"] == "CONFLICT"
    assert result["decision_authority"] == "RULES_ENGINE"
    assert "DECLINED" in result["rules_conflict_reason"]


def test_ai_result_marks_matching_decline_as_aligned(monkeypatch):
    monkeypatch.setattr(
        ai_score,
        "score_xgboost",
        lambda payload: {"recommendation": "DECLINE", "risk_tier": "DECLINED"},
    )

    result = ai_score.get_ai_score(
        {"uw_outcome": "DECLINED", "net_debit_points": 999},
        engine="xgboost",
    )

    assert result["rules_alignment"] == "ALIGNED"
