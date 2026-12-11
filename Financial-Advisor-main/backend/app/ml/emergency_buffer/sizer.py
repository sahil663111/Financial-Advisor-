"""
Dynamic Emergency Buffer Sizer (Volatility & Bootstrap Survival Model).

Learns income coefficient-of-variation (CV), monthly expense volatility, and
fixed-obligation load to size an adaptive emergency buffer (3-12 months) and
estimate 6-month shock survival probability across 500 bootstrap paths.
"""
from datetime import datetime
import math
from statistics import median
from typing import Any, Iterable, Optional

import numpy as np


def _group_monthly(records: Iterable[dict[str, Any]], date_key: str = "date") -> list[float]:
    buckets: dict[str, float] = {}
    for doc in records:
        amt = float(doc.get("amount") or 0.0)
        dt = doc.get(date_key)
        if amt <= 0 or dt is None:
            continue
        if isinstance(dt, datetime):
            ym = dt.strftime("%Y-%m")
        else:
            ym = str(dt)[:7]
        buckets[ym] = buckets.get(ym, 0.0) + amt
    return [buckets[k] for k in sorted(buckets)]


def size_dynamic_emergency_buffer(
    *,
    liquid_assets: float,
    incomes: Iterable[dict[str, Any]],
    expenses: Iterable[dict[str, Any]],
    monthly_emi: float = 0.0,
    monthly_subscriptions: float = 0.0,
    explicit_essential_expense: Optional[float] = None,
    requested_months: Optional[int] = None,
) -> dict[str, Any]:
    """Recommend adaptive emergency fund months and simulate survival across 500 bootstrap shocks."""
    inc_series = _group_monthly(incomes)
    exp_series = _group_monthly(expenses)

    inc_mean = float(np.mean(inc_series)) if inc_series else 0.0
    inc_std = float(np.std(inc_series)) if len(inc_series) >= 2 else 0.0
    income_cv = round(inc_std / max(inc_mean, 1.0), 3) if inc_mean > 0 else 0.35

    if explicit_essential_expense and explicit_essential_expense > 0:
        essential_monthly = float(explicit_essential_expense)
        expense_source = "explicit_input"
    elif exp_series:
        essential_monthly = float(median(exp_series))
        expense_source = "historical_monthly_median"
    else:
        essential_monthly = 0.0
        expense_source = "no_expense_data"

    exp_std = float(np.std(exp_series)) if len(exp_series) >= 2 else 0.15 * essential_monthly
    exp_cv = round(exp_std / max(essential_monthly, 1.0), 3) if essential_monthly > 0 else 0.15

    fixed_load = float(monthly_emi) + float(monthly_subscriptions)
    fixed_ratio = round(fixed_load / max(essential_monthly + fixed_load, 1.0), 3) if (essential_monthly + fixed_load) > 0 else 0.0

    # Adaptive months formula bounded cleanly in [3, 12]
    rec_months_raw = 4.0 + (6.0 * min(income_cv, 0.7)) + (3.0 * min(exp_cv, 0.5)) + (2.0 * min(fixed_ratio, 0.6))
    recommended_months = int(max(3, min(12, round(rec_months_raw))))
    target_months = int(requested_months) if requested_months is not None else recommended_months

    if essential_monthly <= 0:
        return {
            "model_version": "volatility-bootstrap-buffer-v1",
            "available": False,
            "liquid_assets": round(liquid_assets, 2),
            "recommended_months": recommended_months,
            "income_volatility_cv": income_cv,
            "expense_volatility_cv": exp_cv,
            "shock_survival_prob_6m": None,
            "expense_source": expense_source,
        }

    target_corpus = round(essential_monthly * target_months, 2)
    recommended_corpus = round(essential_monthly * recommended_months, 2)
    coverage_months = round(liquid_assets / essential_monthly, 1)

    # 500-path shock simulation: 20% probability of income disruption + spend shocks
    rng = np.random.default_rng(42)
    n_paths = 500
    horizon = 6
    spend_samples = np.array(exp_series, dtype=float) if len(exp_series) >= 3 else np.array([essential_monthly])
    survived = 0
    for _ in range(n_paths):
        buf = float(liquid_assets)
        ok = True
        for _m in range(horizon):
            # Shock month: zero or halved income with expense sample + volatility
            exp_draw = float(rng.choice(spend_samples)) * float(rng.normal(1.0, max(0.05, min(0.25, exp_cv))))
            inc_shock_factor = 0.0 if rng.random() < 0.7 else 0.5
            inc_draw = (inc_mean * inc_shock_factor) if inc_mean > 0 else 0.0
            buf = buf + inc_draw - max(0.0, exp_draw)
            if buf < 0:
                ok = False
                break
        if ok:
            survived += 1

    survival_prob = round(survived / n_paths, 3)
    shortfall = round(max(0.0, target_corpus - liquid_assets), 2)
    surplus = round(max(0.0, liquid_assets - target_corpus), 2)
    status_label = "ADEQUATE" if shortfall == 0 else ("LOW" if coverage_months >= 3 else "CRITICAL")

    return {
        "model_version": "volatility-bootstrap-buffer-v1",
        "available": True,
        "status_label": status_label,
        "liquid_assets": round(liquid_assets, 2),
        "monthly_essential_expense": round(essential_monthly, 2),
        "target_months": target_months,
        "recommended_months": recommended_months,
        "target_corpus": target_corpus,
        "recommended_corpus": recommended_corpus,
        "coverage_months": coverage_months,
        "shortfall_inr": shortfall,
        "surplus_inr": surplus,
        "income_volatility_cv": income_cv,
        "expense_volatility_cv": exp_cv,
        "shock_survival_prob_6m": survival_prob,
        "expense_source": expense_source,
    }
