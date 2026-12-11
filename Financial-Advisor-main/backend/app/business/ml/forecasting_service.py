from datetime import datetime
from typing import Any, List, Tuple
import math
import pandas as pd
import numpy as np
from dateutil.relativedelta import relativedelta
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import TheilSenRegressor

from app.business.ml.schemas import ForecastDataPoint, ForecastResponse, ScenarioRequest


async def fetch_monthly_history(org_id: str, db, months_back: int = 12) -> pd.DataFrame:
    """
    Fetches the historical revenue and expense totals grouped by month
    from POSTED journal entries (voided entries excluded).
    Works identically on both MongoDB Atlas and mongomock_motor.
    """
    now = datetime.utcnow()
    start_date = now - relativedelta(months=months_back)
    start_date = start_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    account_types: dict[str, str] = {}
    async for acc in db.accounts.find({"org_id": org_id}, {"code": 1, "account_type": 1}):
        account_types[acc["code"]] = acc.get("account_type", "")

    monthly_totals: dict[str, dict[str, float]] = {}
    cursor = db.journal_entries.find({
        "org_id": org_id,
        "status": "POSTED",
        "date": {"$gte": start_date},
    })
    async for entry in cursor:
        dt = entry.get("date")
        if not isinstance(dt, datetime):
            continue
        m_y = dt.strftime("%Y-%m")
        bucket = monthly_totals.setdefault(m_y, {"REVENUE": 0.0, "EXPENSE": 0.0})
        for line in entry.get("lines", []):
            acc_type = line.get("account_type") or account_types.get(line.get("account_code", ""), "")
            debit = float(line.get("debit", 0.0) or 0.0)
            credit = float(line.get("credit", 0.0) or 0.0)
            if acc_type == "REVENUE":
                bucket["REVENUE"] += (credit - debit)
            elif acc_type == "EXPENSE":
                bucket["EXPENSE"] += (debit - credit)

    if not monthly_totals:
        return pd.DataFrame(columns=["month", "REVENUE", "EXPENSE"])

    rows = [
        {"month": m, "REVENUE": round(vals["REVENUE"], 2), "EXPENSE": round(vals["EXPENSE"], 2)}
        for m, vals in sorted(monthly_totals.items())
    ]
    return pd.DataFrame(rows)


def _forecast_last_value(y: np.ndarray, periods: int) -> List[float]:
    val = max(0.0, float(y[-1])) if len(y) else 0.0
    return [val] * periods


def _forecast_recent_median(y: np.ndarray, periods: int) -> List[float]:
    val = max(0.0, float(np.median(y[-3:]))) if len(y) else 0.0
    return [val] * periods


def _forecast_theil_sen(y: np.ndarray, periods: int) -> List[float]:
    n = len(y)
    if n < 3:
        return _forecast_recent_median(y, periods)
    X = np.arange(n, dtype=float).reshape(-1, 1)
    model = TheilSenRegressor(random_state=42)
    model.fit(X, y)
    X_fut = np.arange(n, n + periods, dtype=float).reshape(-1, 1)
    return [max(0.0, float(p)) for p in model.predict(X_fut)]


def _forecast_seasonal_blend(y: np.ndarray, periods: int) -> List[float]:
    n = len(y)
    recent_med = float(np.median(y[-3:])) if n else 0.0
    preds = []
    for i in range(periods):
        if n >= 12:
            seasonal_idx = n - 12 + (i % 12)
            seasonal_val = float(y[seasonal_idx])
            pred = 0.6 * seasonal_val + 0.4 * recent_med
        elif n >= 4:
            # Blend recent median with short-term momentum
            slope = (float(y[-1]) - float(y[-min(n, 4)])) / max(1, min(n, 4) - 1)
            pred = recent_med + 0.35 * slope * (i + 1)
        else:
            pred = recent_med
        preds.append(max(0.0, pred))
    return preds


def _forecast_gradient_boosting(y: np.ndarray, periods: int) -> List[float]:
    n = len(y)
    if n < 7:
        return _forecast_seasonal_blend(y, periods)

    X_rows, targets = [], []
    for idx in range(2, n):
        lag1 = float(y[idx - 1])
        lag2 = float(y[idx - 2])
        roll3 = float(np.mean(y[max(0, idx - 3):idx]))
        trend = float(idx)
        X_rows.append([lag1, lag2, roll3, trend])
        targets.append(float(y[idx]))

    gbr = GradientBoostingRegressor(
        n_estimators=60,
        max_depth=2,
        learning_rate=0.08,
        random_state=42,
    )
    gbr.fit(np.asarray(X_rows, dtype=float), np.asarray(targets, dtype=float))

    hist = list(map(float, y))
    preds = []
    for i in range(periods):
        lag1 = hist[-1]
        lag2 = hist[-2]
        roll3 = float(np.mean(hist[-3:]))
        trend = float(len(hist))
        pred = max(0.0, float(gbr.predict([[lag1, lag2, roll3, trend]])[0]))
        preds.append(pred)
        hist.append(pred)
    return preds


_CANDIDATE_MODELS = {
    "last_value": _forecast_last_value,
    "recent_median": _forecast_recent_median,
    "theil_sen_robust": _forecast_theil_sen,
    "seasonal_blend": _forecast_seasonal_blend,
    "gradient_boosting": _forecast_gradient_boosting,
}


def compute_forecast_with_backtest(series: pd.Series, periods: int = 3) -> dict[str, Any]:
    """
    Compare multiple forecasting algorithms via rolling-origin backtesting,
    pick the lowest-MAE model, and generate prediction intervals.
    """
    y = np.asarray(series.values, dtype=float)
    n = len(y)

    if n < 2:
        val = max(0.0, float(y[-1])) if n == 1 else 0.0
        return {
            "preds": [val] * periods,
            "lows": [max(0.0, val * 0.85)] * periods,
            "highs": [val * 1.15] * periods,
            "selected_model": "last_value",
            "backtest_mae": None,
            "model_comparisons": [],
        }

    # Rolling-origin 1-step backtest over recent holdout points
    eval_steps = min(4, max(1, n // 3))
    min_train = max(2, n - eval_steps)

    comparisons = []
    best_name = "recent_median"
    best_mae = float("inf")
    best_residuals: list[float] = []

    for name, fn in _CANDIDATE_MODELS.items():
        if name == "gradient_boosting" and min_train < 7:
            continue
        if name == "theil_sen_robust" and min_train < 3:
            continue

        errs = []
        resids = []
        for split in range(min_train, n):
            train_y = y[:split]
            actual = float(y[split])
            pred = fn(train_y, 1)[0]
            errs.append(abs(actual - pred))
            resids.append(actual - pred)

        mae = float(np.mean(errs)) if errs else float("inf")
        comparisons.append({"model": name, "mae": round(mae, 2)})
        if mae < best_mae:
            best_mae = mae
            best_name = name
            best_residuals = resids

    comparisons.sort(key=lambda c: c["mae"])
    preds = _CANDIDATE_MODELS[best_name](y, periods)

    # Interval width from backtest errors or empirical MAD
    if best_residuals:
        scale = max(float(np.std(best_residuals)), float(best_mae * 1.25), float(np.mean(y) * 0.05))
    else:
        scale = max(float(np.std(y)) * 0.5, float(np.mean(y) * 0.1))

    lows, highs = [], []
    for i, p in enumerate(preds):
        horizon_factor = math.sqrt(i + 1)
        margin = 1.645 * scale * horizon_factor  # ~90% interval
        lows.append(max(0.0, round(p - margin, 2)))
        highs.append(round(p + margin, 2))

    return {
        "preds": [round(p, 2) for p in preds],
        "lows": lows,
        "highs": highs,
        "selected_model": best_name,
        "backtest_mae": round(best_mae, 2) if math.isfinite(best_mae) else None,
        "model_comparisons": comparisons,
    }


def compute_forecast(series: pd.Series, periods: int = 3) -> Tuple[List[float], List[float], List[float]]:
    """Backward-compatible wrapper returning (preds, lows, highs)."""
    res = compute_forecast_with_backtest(series, periods)
    return res["preds"], res["lows"], res["highs"]


async def generate_cashflow_forecast(org_id: str, db, months_back: int = 12, forecast_months: int = 3) -> ForecastResponse:
    """
    Fetches historical data, runs rolling-origin backtested forecasting,
    and returns a formatted ForecastResponse with model selection metadata.
    """
    df = await fetch_monthly_history(org_id, db, months_back)

    rev_forecast, exp_forecast, net_forecast = [], [], []

    if df.empty:
        return ForecastResponse(
            revenue_forecast=[],
            expense_forecast=[],
            net_cash_forecast=[],
            last_updated=datetime.utcnow(),
            model_metadata={"note": "No posted revenue/expense history available"},
        )

    for _, row in df.iterrows():
        month_str = row["month"]
        rev_val = float(row["REVENUE"])
        exp_val = float(row["EXPENSE"])
        net_val = rev_val - exp_val

        rev_forecast.append(ForecastDataPoint(date=month_str, actual_value=rev_val))
        exp_forecast.append(ForecastDataPoint(date=month_str, actual_value=exp_val))
        net_forecast.append(ForecastDataPoint(date=month_str, actual_value=net_val))

    rev_bt = compute_forecast_with_backtest(df["REVENUE"], forecast_months)
    exp_bt = compute_forecast_with_backtest(df["EXPENSE"], forecast_months)

    rev_preds, rev_lows, rev_highs = rev_bt["preds"], rev_bt["lows"], rev_bt["highs"]
    exp_preds, exp_lows, exp_highs = exp_bt["preds"], exp_bt["lows"], exp_bt["highs"]

    last_month_str = df["month"].iloc[-1]
    last_date = datetime.strptime(last_month_str, "%Y-%m")

    for i in range(forecast_months):
        future_date = last_date + relativedelta(months=i + 1)
        future_str = future_date.strftime("%Y-%m")

        rev_forecast.append(ForecastDataPoint(
            date=future_str,
            forecast_value=rev_preds[i],
            lower_bound=rev_lows[i],
            upper_bound=rev_highs[i],
        ))

        exp_forecast.append(ForecastDataPoint(
            date=future_str,
            forecast_value=exp_preds[i],
            lower_bound=exp_lows[i],
            upper_bound=exp_highs[i],
        ))

        net_pred = round(rev_preds[i] - exp_preds[i], 2)
        net_low = round(rev_lows[i] - exp_highs[i], 2)
        net_high = round(rev_highs[i] - exp_lows[i], 2)

        net_forecast.append(ForecastDataPoint(
            date=future_str,
            forecast_value=net_pred,
            lower_bound=net_low,
            upper_bound=net_high,
        ))

    model_metadata = {
        "selection_method": "rolling_origin_backtest_mae",
        "history_months": len(df),
        "revenue_model": rev_bt["selected_model"],
        "revenue_backtest_mae": rev_bt["backtest_mae"],
        "revenue_candidates": rev_bt["model_comparisons"],
        "expense_model": exp_bt["selected_model"],
        "expense_backtest_mae": exp_bt["backtest_mae"],
        "expense_candidates": exp_bt["model_comparisons"],
    }

    response = ForecastResponse(
        revenue_forecast=rev_forecast,
        expense_forecast=exp_forecast,
        net_cash_forecast=net_forecast,
        last_updated=datetime.utcnow(),
        model_metadata=model_metadata,
    )

    await db.forecasts.insert_one({
        "org_id": org_id,
        "forecast_type": "CASHFLOW_REVENUE_EXPENSE",
        "data": response.model_dump(),
        "created_at": datetime.utcnow(),
    })

    return response


async def simulate_scenario(org_id: str, db, req: ScenarioRequest, months_back: int = 12, forecast_months: int = 3) -> ForecastResponse:
    """
    Runs a scenario simulation by applying modifiers to the historical baseline before forecasting.
    Does NOT save to DB.
    """
    df = await fetch_monthly_history(org_id, db, months_back)

    if df.empty:
        return ForecastResponse(
            revenue_forecast=[],
            expense_forecast=[],
            net_cash_forecast=[],
            last_updated=datetime.utcnow(),
        )

    rev_multiplier = 1.0 + (req.revenue_change_pct / 100.0)
    exp_multiplier = 1.0 + (req.expense_change_pct / 100.0)
    fixed_cost = req.new_fixed_cost_monthly

    df["REVENUE"] = df["REVENUE"] * rev_multiplier
    df["EXPENSE"] = (df["EXPENSE"] * exp_multiplier) + fixed_cost

    rev_forecast, exp_forecast, net_forecast = [], [], []

    for _, row in df.iterrows():
        month_str = row["month"]
        rev_val = float(row["REVENUE"])
        exp_val = float(row["EXPENSE"])
        net_val = rev_val - exp_val

        rev_forecast.append(ForecastDataPoint(date=month_str, actual_value=rev_val))
        exp_forecast.append(ForecastDataPoint(date=month_str, actual_value=exp_val))
        net_forecast.append(ForecastDataPoint(date=month_str, actual_value=net_val))

    rev_bt = compute_forecast_with_backtest(df["REVENUE"], forecast_months)
    exp_bt = compute_forecast_with_backtest(df["EXPENSE"], forecast_months)

    rev_preds, rev_lows, rev_highs = rev_bt["preds"], rev_bt["lows"], rev_bt["highs"]
    exp_preds, exp_lows, exp_highs = exp_bt["preds"], exp_bt["lows"], exp_bt["highs"]

    last_month_str = df["month"].iloc[-1]
    last_date = datetime.strptime(last_month_str, "%Y-%m")

    for i in range(forecast_months):
        future_date = last_date + relativedelta(months=i + 1)
        future_str = future_date.strftime("%Y-%m")

        rev_forecast.append(ForecastDataPoint(
            date=future_str,
            forecast_value=rev_preds[i],
            lower_bound=rev_lows[i],
            upper_bound=rev_highs[i],
        ))

        exp_forecast.append(ForecastDataPoint(
            date=future_str,
            forecast_value=exp_preds[i],
            lower_bound=exp_lows[i],
            upper_bound=exp_highs[i],
        ))

        net_pred = round(rev_preds[i] - exp_preds[i], 2)
        net_low = round(rev_lows[i] - exp_highs[i], 2)
        net_high = round(rev_highs[i] - exp_lows[i], 2)

        net_forecast.append(ForecastDataPoint(
            date=future_str,
            forecast_value=net_pred,
            lower_bound=net_low,
            upper_bound=net_high,
        ))

    return ForecastResponse(
        revenue_forecast=rev_forecast,
        expense_forecast=exp_forecast,
        net_cash_forecast=net_forecast,
        last_updated=datetime.utcnow(),
        model_metadata={
            "selection_method": "rolling_origin_backtest_mae",
            "revenue_model": rev_bt["selected_model"],
            "expense_model": exp_bt["selected_model"],
        },
    )
