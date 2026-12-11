"""Unit tests for the Individual Monte Carlo FIRE & Stress-Test Simulation Engine."""
from app.individual.simulations.engine import (
    compute_fire_milestones,
    run_monte_carlo_simulation,
)


def test_monte_carlo_percentile_ordering():
    res = run_monte_carlo_simulation(
        current_age=30,
        retirement_age=55,
        life_expectancy=85,
        current_corpus=2_000_000,
        monthly_income=150_000,
        monthly_expenses=60_000,
        monthly_sip=50_000,
        num_simulations=200,
        seed=123,
    )
    assert res["simulations_run"] == 200
    assert 0.0 <= res["success_probability_pct"] <= 100.0
    assert len(res["fan_chart"]) == (85 - 30 + 1)

    ret = res["corpus_at_retirement_real"]
    assert ret["p10"] <= ret["p50"] <= ret["p90"]


def test_severe_shocks_degrade_median_outcome():
    base = run_monte_carlo_simulation(
        current_age=32,
        retirement_age=55,
        current_corpus=1_500_000,
        monthly_expenses=55_000,
        monthly_sip=45_000,
        num_simulations=250,
        seed=99,
    )
    stressed = run_monte_carlo_simulation(
        current_age=32,
        retirement_age=55,
        current_corpus=1_500_000,
        monthly_expenses=55_000,
        monthly_sip=45_000,
        num_simulations=250,
        seed=99,
        shocks=[
            {"year_offset": 1, "type": "MARKET_CRASH", "magnitude_pct": 45},
            {"year_offset": 2, "type": "JOB_LOSS", "duration_months": 12},
            {"year_offset": 3, "type": "LUMP_EXPENSE", "amount": 1_500_000},
        ],
    )
    assert stressed["corpus_at_retirement_real"]["p50"] < base["corpus_at_retirement_real"]["p50"]


def test_fire_milestones_tier_ordering():
    fire = compute_fire_milestones(
        current_age=30,
        target_fire_age=55,
        monthly_expenses=60_000,
        current_investments=1_000_000,
        monthly_sip=50_000,
    )
    assert fire["coast_fire_target"] < fire["regular_fire_target"]
    assert fire["lean_fire_target"] < fire["regular_fire_target"] < fire["fat_fire_target"]
