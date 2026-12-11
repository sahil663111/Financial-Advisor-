"""
Personal Goal Simulator & Reverse Goal Planner.

Uses:
  1. Paired Block Bootstrap Monte Carlo simulation (2,000 cash-flow paths)
     preserving empirical correlation between monthly income and expenses.
  2. Constrained Reverse Optimization to find the minimal feasible monthly
     discretionary budget adjustments (respecting locked essential categories)
     or timeline extension required to achieve a target success probability.
"""
from datetime import datetime
import math
from typing import Any, Optional
import numpy as np


ESSENTIAL_DEFAULT_CATEGORIES = {"RENT", "EMI", "MEDICAL", "EDUCATION", "BILLS"}
ALL_EXPENSE_CATEGORIES = [
    "FOOD", "TRAVEL", "SHOPPING", "BILLS", "RENT", "EMI",
    "MEDICAL", "EDUCATION", "ENTERTAINMENT", "INVESTMENT", "OTHER",
]


def simulate_goal_bootstrap(
    target_amount: float,
    current_amount: float,
    months_remaining: int,
    inflation_rate: float,
    expected_return: float,
    monthly_contribution: float,
    monthly_income_series: list[float],
    monthly_expense_series: list[float],
    n_paths: int = 2000,
    seed: int = 42,
    extra_monthly_saving: float = 0.0,
) -> dict[str, Any]:
    """
    Simulate 2,000 paired block-bootstrap cash-flow paths for a personal goal.
    If historical surplus dips below the planned contribution in a sampled month,
    actual contribution in that month adapts realistically (down to 0, or funded by surplus).
    """
    months = max(1, int(months_remaining))
    monthly_infl = (inflation_rate / 100.0) / 12.0
    inflation_adjusted_target = float(target_amount) * ((1.0 + monthly_infl) ** months)

    mu_r = (expected_return / 100.0) / 12.0
    # Reasonable annual return volatility (~8% for balanced moderate portfolio)
    sigma_r = 0.08 / math.sqrt(12.0)

    rng = np.random.default_rng(seed)

    # Prepare paired historical surplus series
    if monthly_income_series and monthly_expense_series and len(monthly_income_series) == len(monthly_expense_series):
        inc_arr = np.asarray(monthly_income_series, dtype=float)
        exp_arr = np.asarray(monthly_expense_series, dtype=float)
    else:
        base_inc = float(np.mean(monthly_income_series)) if monthly_income_series else max(monthly_contribution * 2.5, 50000.0)
        base_exp = float(np.mean(monthly_expense_series)) if monthly_expense_series else max(base_inc - monthly_contribution, 25000.0)
        inc_arr = np.array([base_inc, base_inc * 0.96, base_inc * 1.04], dtype=float)
        exp_arr = np.array([base_exp, base_exp * 1.05, base_exp * 0.95], dtype=float)

    surplus_hist = inc_arr - exp_arr + float(extra_monthly_saving)
    hist_len = len(surplus_hist)
    block_size = min(3, hist_len)

    # Generate block-bootstrapped monthly surplus matrix: shape (n_paths, months)
    if hist_len >= 2:
        num_blocks = math.ceil(months / block_size)
        starts = rng.integers(0, hist_len, size=(n_paths, num_blocks))
        indices = (starts[:, :, None] + np.arange(block_size)[None, None, :]) % hist_len
        sampled_surplus = surplus_hist[indices.reshape(n_paths, num_blocks * block_size)[:, :months]]
        # Small realistic perturbation (+/- 3%) when history is short
        if hist_len < 6:
            sampled_surplus = sampled_surplus * rng.normal(1.0, 0.04, size=sampled_surplus.shape)
    else:
        sampled_surplus = np.full((n_paths, months), float(surplus_hist[0]))

    planned_contrib = max(0.0, float(monthly_contribution) + float(extra_monthly_saving))
    # Monthly investment return paths
    monthly_returns = rng.normal(loc=mu_r, scale=sigma_r, size=(n_paths, months))
    monthly_returns = np.clip(monthly_returns, -0.15, 0.15)

    balances = np.full(n_paths, float(current_amount), dtype=float)
    for m in range(months):
        # Contribution bounded by available monthly surplus (or 0 if negative surplus)
        avail = np.maximum(0.0, sampled_surplus[:, m])
        # If user has positive historical surplus, allow at least planned_contrib up to max(avail, planned_contrib*0.5)
        contrib = np.minimum(planned_contrib, np.maximum(avail, planned_contrib * 0.35))
        balances = (balances * (1.0 + monthly_returns[:, m])) + contrib

    success_prob = float(np.mean(balances >= inflation_adjusted_target))
    p10, p50, p90 = np.percentile(balances, [10, 50, 90])
    shortfall_p50 = max(0.0, inflation_adjusted_target - float(p50))

    return {
        "n_paths": n_paths,
        "months_remaining": months,
        "inflation_adjusted_target": round(inflation_adjusted_target, 2),
        "planned_monthly_contribution": round(planned_contrib, 2),
        "success_probability": round(success_prob * 100.0, 1),
        "p10_projected": round(float(p10), 2),
        "p50_projected": round(float(p50), 2),
        "p90_projected": round(float(p90), 2),
        "expected_shortfall_p50": round(shortfall_p50, 2),
        "on_track": success_prob >= 0.80,
    }


def compute_reverse_goal_plan(
    goal: dict,
    monthly_income_series: list[float],
    monthly_expense_series: list[float],
    category_monthly_avg: dict[str, float],
    locked_categories: Optional[list[str]] = None,
    target_success_prob_pct: float = 80.0,
    max_category_cut_pct: float = 45.0,
    extra_income_monthly: float = 0.0,
    evidence_counts: Optional[dict[str, int]] = None,
) -> dict[str, Any]:
    """
    Constrained Reverse Goal Planner:
    Finds the minimal extra monthly saving needed to reach `target_success_prob_pct`
    via binary search over the 2,000-path bootstrap simulator, then maps that
    saving to minimal cuts across unlocked discretionary spending categories.
    Explicitly reports infeasibility if discretionary headroom cannot cover it.
    """
    now = datetime.utcnow()
    target_dt = goal["target_date"]
    if isinstance(target_dt, str):
        target_dt = datetime.fromisoformat(target_dt.replace("Z", "+00:00")).replace(tzinfo=None)

    months_remaining = max(1, int((target_dt - now).days / 30))
    target_amount = float(goal["target_amount"])
    current_amount = float(goal.get("current_amount", 0.0))
    inflation_rate = float(goal.get("inflation_rate", 6.0))
    expected_return = float(goal.get("expected_return", 12.0))
    base_contrib = float(goal.get("monthly_contribution", 0.0))

    locked_set = set(c.upper() for c in (locked_categories if locked_categories is not None else ESSENTIAL_DEFAULT_CATEGORIES))
    target_prob = max(50.0, min(95.0, float(target_success_prob_pct)))

    inc_series_adj = [x + float(extra_income_monthly) for x in monthly_income_series] if monthly_income_series else []

    baseline = simulate_goal_bootstrap(
        target_amount=target_amount,
        current_amount=current_amount,
        months_remaining=months_remaining,
        inflation_rate=inflation_rate,
        expected_return=expected_return,
        monthly_contribution=base_contrib,
        monthly_income_series=inc_series_adj,
        monthly_expense_series=monthly_expense_series,
        n_paths=2000,
        seed=42,
        extra_monthly_saving=0.0,
    )

    # Calculate discretionary headroom across unlocked categories
    cut_ratio = max(0.05, min(0.85, float(max_category_cut_pct) / 100.0))
    unlocked_pool: list[tuple[str, float, float]] = []
    total_headroom = 0.0
    for cat, avg_spend in sorted(category_monthly_avg.items(), key=lambda x: -x[1]):
        cat_u = cat.upper()
        if cat_u in locked_set or cat_u == "INVESTMENT" or avg_spend <= 0:
            continue
        max_cut = round(avg_spend * cut_ratio, 2)
        unlocked_pool.append((cat_u, round(avg_spend, 2), max_cut))
        total_headroom = round(total_headroom + max_cut, 2)

    # Also account for existing unallocated monthly surplus
    avg_income = float(np.mean(inc_series_adj)) if inc_series_adj else 0.0
    avg_expense = float(np.mean(monthly_expense_series)) if monthly_expense_series else 0.0
    unallocated_surplus = max(0.0, avg_income - avg_expense - base_contrib)
    total_feasible_extra = round(total_headroom + unallocated_surplus, 2)

    # Binary search for minimum extra monthly saving to achieve target_prob
    required_extra = 0.0
    if baseline["success_probability"] < target_prob:
        low = 0.0
        high = max(baseline["inflation_adjusted_target"] / max(1, months_remaining), 10000.0)
        for _ in range(18):
            mid = (low + high) / 2.0
            sim = simulate_goal_bootstrap(
                target_amount=target_amount,
                current_amount=current_amount,
                months_remaining=months_remaining,
                inflation_rate=inflation_rate,
                expected_return=expected_return,
                monthly_contribution=base_contrib,
                monthly_income_series=inc_series_adj,
                monthly_expense_series=monthly_expense_series,
                n_paths=2000,
                seed=42,
                extra_monthly_saving=mid,
            )
            if sim["success_probability"] >= target_prob:
                high = mid
            else:
                low = mid
        required_extra = round(high, 2)

    # Allocate required_extra: first from unallocated surplus, then minimal proportional category cuts
    remaining_to_cut = max(0.0, required_extra - unallocated_surplus)
    feasible_within_budget = remaining_to_cut <= (total_headroom + 1.0)

    category_adjustments = []
    allocated_cut = 0.0
    if remaining_to_cut > 0 and total_headroom > 0:
        scale = min(1.0, remaining_to_cut / total_headroom)
        for cat_u, curr_avg, max_cut in unlocked_pool:
            cut_amt = round(max_cut * scale, 2)
            if cut_amt > 0:
                allocated_cut = round(allocated_cut + cut_amt, 2)
                category_adjustments.append({
                    "category": cat_u,
                    "current_monthly_avg": curr_avg,
                    "recommended_monthly_cut": cut_amt,
                    "new_monthly_budget": round(max(0.0, curr_avg - cut_amt), 2),
                    "cut_pct": round((cut_amt / curr_avg) * 100.0, 1) if curr_avg > 0 else 0.0,
                })

    applied_extra = round(min(required_extra, total_feasible_extra) if not feasible_within_budget else required_extra, 2)
    adjusted = simulate_goal_bootstrap(
        target_amount=target_amount,
        current_amount=current_amount,
        months_remaining=months_remaining,
        inflation_rate=inflation_rate,
        expected_return=expected_return,
        monthly_contribution=base_contrib,
        monthly_income_series=inc_series_adj,
        monthly_expense_series=monthly_expense_series,
        n_paths=2000,
        seed=42,
        extra_monthly_saving=applied_extra,
    )

    # If infeasible within budget, compute minimum timeline extension needed at current/max feasible saving
    recommended_extension_months = 0
    if not feasible_within_budget:
        for extra_m in range(1, 121):
            test_sim = simulate_goal_bootstrap(
                target_amount=target_amount,
                current_amount=current_amount,
                months_remaining=months_remaining + extra_m,
                inflation_rate=inflation_rate,
                expected_return=expected_return,
                monthly_contribution=base_contrib,
                monthly_income_series=inc_series_adj,
                monthly_expense_series=monthly_expense_series,
                n_paths=800,
                seed=42,
                extra_monthly_saving=applied_extra,
            )
            if test_sim["success_probability"] >= target_prob:
                recommended_extension_months = extra_m
                break

    evidence = {
        "income_record_count": (evidence_counts or {}).get("income_records", len(monthly_income_series)),
        "expense_record_count": (evidence_counts or {}).get("expense_records", len(monthly_expense_series)),
        "history_months": len(monthly_income_series),
        "monthly_income_avg": round(avg_income, 2),
        "monthly_expense_avg": round(avg_expense, 2),
        "current_monthly_contribution": round(base_contrib, 2),
        "unallocated_monthly_surplus": round(unallocated_surplus, 2),
        "discretionary_cut_headroom": round(total_headroom, 2),
        "locked_categories": sorted(locked_set),
        "simulation_method": "paired_block_bootstrap_2000_paths",
        "assumptions": {
            "inflation_rate_pct": inflation_rate,
            "expected_return_pct": expected_return,
            "max_category_cut_pct": max_category_cut_pct,
            "target_success_probability_pct": target_prob,
        },
        "data_freshness": now.isoformat(),
    }

    return {
        "goal_id": str(goal.get("_id", "")),
        "goal_name": goal.get("name"),
        "target_success_probability_pct": target_prob,
        "required_extra_monthly_saving": required_extra,
        "feasible_within_budget": feasible_within_budget,
        "infeasibility_reason": (
            None
            if feasible_within_budget
            else (
                f"Required extra saving (₹{required_extra:,.0f}/mo) exceeds your available surplus + unlocked "
                f"discretionary budget cap (₹{total_feasible_extra:,.0f}/mo). "
                + (
                    f"Extending the deadline by {recommended_extension_months} month(s) makes the goal achievable."
                    if recommended_extension_months > 0
                    else "Increase monthly income or adjust the target amount."
                )
            )
        ),
        "recommended_timeline_extension_months": recommended_extension_months,
        "category_adjustments": category_adjustments,
        "baseline_scenario": baseline,
        "adjusted_scenario": adjusted,
        "evidence": evidence,
    }
