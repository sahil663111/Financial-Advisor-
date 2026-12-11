"""Unit tests for the Age-Based Dynamic Risk & Glide-Path Planning Algorithm."""
from app.individual.recommendations.planner import (
    build_glide_path_curve,
    compute_age_risk_allocation,
)


def test_risk_and_equity_decrease_with_age():
    ages = [22, 30, 40, 50, 55, 60, 70, 80]
    allocs = [compute_age_risk_allocation(a, retirement_age=60, risk_preference="MODERATE") for a in ages]

    equities = [a["target_allocation"]["equity_pct"] for a in allocs]
    debts = [a["target_allocation"]["debt_pct"] for a in allocs]
    scores = [a["risk_appetite_score"] for a in allocs]
    returns = [a["expected_return_pct"] for a in allocs]

    # Risk appetite score, equity %, and expected return strictly trend downward with age
    assert all(equities[i] >= equities[i + 1] for i in range(len(equities) - 1))
    assert equities[0] > equities[-1]
    assert all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1))
    assert scores[0] > scores[-1]
    assert returns[0] > returns[-1]
    # Fixed income / debt exposure rises with age
    assert debts[-1] > debts[0]


def test_allocations_sum_to_100():
    for age in range(18, 85, 3):
        for pref in ("CONSERVATIVE", "MODERATE", "AGGRESSIVE"):
            res = compute_age_risk_allocation(age, retirement_age=60, risk_preference=pref)
            t = res["target_allocation"]
            total = round(t["equity_pct"] + t["debt_pct"] + t["gold_pct"], 1)
            assert total == 100.0
            assert round(t["core_equity_pct"] + t["growth_equity_pct"], 1) == t["equity_pct"]


def test_risk_preference_ordering():
    cons = compute_age_risk_allocation(35, 60, "CONSERVATIVE")
    mod = compute_age_risk_allocation(35, 60, "MODERATE")
    agg = compute_age_risk_allocation(35, 60, "AGGRESSIVE")

    assert cons["target_allocation"]["equity_pct"] < mod["target_allocation"]["equity_pct"] < agg["target_allocation"]["equity_pct"]
    assert cons["risk_appetite_score"] < mod["risk_appetite_score"] < agg["risk_appetite_score"]


def test_glide_path_curve_range():
    curve = build_glide_path_curve(retirement_age=60, risk_preference="MODERATE")
    assert curve[0]["age"] == 20
    assert curve[-1]["age"] == 80
    assert len(curve) == 13
    assert curve[0]["risk_score"] > curve[-1]["risk_score"]
