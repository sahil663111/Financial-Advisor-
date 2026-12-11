"""
Mid-Month Budget Overrun & Category Spend Forecaster.

Learns cumulative day-of-month spending curves across historical months via
regularized Ridge regression (with damped median pace fallback on sparse histories),
predicts month-end category totals with p10/p90 prediction intervals, and outputs
a calibrated overrun probability relative to each user budget limit.
"""
from calendar import monthrange
from datetime import datetime
import math
from statistics import median
from typing import Any, Iterable, Optional

import numpy as np
from sklearn.linear_model import Ridge


def _parse_dt(val: Any) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None
    return None


def _sigmoid(z: float) -> float:
    z = max(-20.0, min(20.0, z))
    return 1.0 / (1.0 + math.exp(-z))


class BudgetOverrunForecaster:
    """Predicts month-end category spend and budget overrun risk."""

    model_version: str = "ridge-pace-v1"

    def forecast_all(
        self,
        budgets: list[dict[str, Any]],
        expenses: Iterable[dict[str, Any]],
        reference_date: Optional[datetime] = None,
    ) -> dict[str, Any]:
        now = (reference_date or datetime.utcnow()).replace(tzinfo=None)
        days_in_month = monthrange(now.year, now.month)[1]
        cur_day = max(1, min(days_in_month, now.day))
        cur_ym = (now.year, now.month)

        # Group expenses by category -> {(year, month): daily_amounts[day]}
        by_cat_month: dict[str, dict[tuple[int, int], dict[int, float]]] = {}
        for exp in expenses:
            cat = str(exp.get("category") or "OTHER").upper()
            amt = float(exp.get("amount") or 0.0)
            dt = _parse_dt(exp.get("date"))
            if amt <= 0 or dt is None:
                continue
            ym = (dt.year, dt.month)
            m_map = by_cat_month.setdefault(cat, {}).setdefault(ym, {})
            m_map[dt.day] = m_map.get(dt.day, 0.0) + amt

        forecasts: dict[str, dict[str, Any]] = {}
        overrun_alerts: list[dict[str, Any]] = []

        for b in budgets:
            cat = str(b.get("category") or "OTHER").upper()
            limit_amt = float(b.get("monthly_limit") or 0.0)
            spent_mtd = float(b.get("spent") or 0.0)
            cat_months = by_cat_month.get(cat, {})

            # If budgets router already computed spent_mtd, respect max with raw expense sum
            cur_month_days = cat_months.get(cur_ym, {})
            raw_cur = sum(v for d, v in cur_month_days.items() if d <= cur_day)
            spent_mtd = max(spent_mtd, round(raw_cur, 2))

            hist_months = {ym: dmap for ym, dmap in cat_months.items() if ym < cur_ym}
            pred = self._forecast_category(
                category=cat,
                limit_amt=limit_amt,
                spent_mtd=spent_mtd,
                cur_day=cur_day,
                days_in_month=days_in_month,
                hist_months=hist_months,
            )
            forecasts[cat] = pred
            if pred["overrun_probability"] >= 0.55 or pred["risk_level"] in ("HIGH", "EXCEEDED"):
                overrun_alerts.append(pred)

        return {
            "model_version": self.model_version,
            "as_of": now.isoformat(),
            "day_of_month": cur_day,
            "days_in_month": days_in_month,
            "forecasts": list(forecasts.values()),
            "by_category": forecasts,
            "high_risk_count": len(overrun_alerts),
            "high_risk_categories": [a["category"] for a in overrun_alerts],
        }

    def _forecast_category(
        self,
        *,
        category: str,
        limit_amt: float,
        spent_mtd: float,
        cur_day: int,
        days_in_month: int,
        hist_months: dict[tuple[int, int], dict[int, float]],
    ) -> dict[str, Any]:
        month_totals = [sum(dmap.values()) for dmap in hist_months.values() if sum(dmap.values()) > 0]
        X_rows: list[list[float]] = []
        y_vals: list[float] = []

        for (yr, mo), dmap in hist_months.items():
            total_m = sum(dmap.values())
            if total_m <= 0:
                continue
            dim = monthrange(yr, mo)[1]
            cum = 0.0
            for d in range(1, dim + 1):
                cum += dmap.get(d, 0.0)
                if d % 3 == 0 or d == cur_day:
                    frac = d / float(dim)
                    pace_est = cum / max(frac, 0.1)
                    X_rows.append([cum, pace_est, frac])
                    y_vals.append(total_m)

        cur_frac = cur_day / float(days_in_month)
        naive_pace = spent_mtd / max(cur_frac, 0.15)
        hist_med = median(month_totals) if month_totals else naive_pace

        method = "damped_pace"
        std_err = max(0.12 * max(naive_pace, hist_med, 100.0), 250.0)
        if len(X_rows) >= 12 and len(month_totals) >= 2:
            X = np.asarray(X_rows, dtype=float)
            y = np.asarray(y_vals, dtype=float)
            model = Ridge(alpha=5.0)
            model.fit(X, y)
            preds_train = model.predict(X)
            resid = y - preds_train
            std_err = max(float(np.std(resid)), 0.08 * hist_med, 200.0)
            raw_pred = float(model.predict(np.asarray([[spent_mtd, naive_pace, cur_frac]], dtype=float))[0])
            # Shrink extreme early-month predictions toward historical median
            weight_pace = min(0.88, max(0.35, cur_frac ** 0.7))
            projected = max(spent_mtd, weight_pace * raw_pred + (1.0 - weight_pace) * hist_med)
            method = "ridge_pace_regression"
        else:
            # Sparse-history damped shrinkage so day-2 spikes do not explode
            weight_pace = min(0.85, max(0.25, cur_frac))
            projected = max(spent_mtd, weight_pace * naive_pace + (1.0 - weight_pace) * hist_med)

        projected = round(float(projected), 2)
        p10 = round(max(spent_mtd, projected - 1.28 * std_err), 2)
        p90 = round(max(projected, projected + 1.28 * std_err), 2)
        predicted_overrun = round(max(0.0, projected - limit_amt), 2) if limit_amt > 0 else 0.0

        if limit_amt <= 0:
            overrun_prob = 0.0
            risk_level = "UNCONFIGURED"
        elif spent_mtd >= limit_amt:
            overrun_prob = 1.0
            risk_level = "EXCEEDED"
        else:
            z = (projected - limit_amt) / max(std_err, 0.1 * limit_amt, 1.0)
            overrun_prob = round(_sigmoid(1.5 * z), 3)
            if overrun_prob >= 0.7:
                risk_level = "HIGH"
            elif overrun_prob >= 0.4:
                risk_level = "MODERATE"
            else:
                risk_level = "LOW"

        daily_rate = spent_mtd / float(cur_day)
        days_to_exhaust = None
        if limit_amt > spent_mtd and daily_rate > 0:
            days_to_exhaust = round((limit_amt - spent_mtd) / daily_rate, 1)

        return {
            "category": category,
            "method": method,
            "history_months": len(month_totals),
            "spent_mtd": round(spent_mtd, 2),
            "monthly_limit": round(limit_amt, 2),
            "projected_month_end": projected,
            "interval_p10": p10,
            "interval_p90": p90,
            "predicted_overrun_inr": predicted_overrun,
            "overrun_probability": overrun_prob,
            "risk_level": risk_level,
            "days_to_exhaust_limit": days_to_exhaust,
        }
