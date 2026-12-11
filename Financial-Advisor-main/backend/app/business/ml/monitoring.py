"""
ML & Decision-Intelligence Monitoring Service.
Tracks model versions, training sources, invoice-delay metrics, anomaly rates,
reconciliation acceptance/concept drift, feature distribution (data) drift,
and model lifecycle recommendations per organization.
"""
from datetime import datetime, timedelta
import math
from typing import Any

from app.business.ml.invoice_delay_service import _get_active_bundle, _parse_dt


def _z_shift(current_mean: float, baseline_mean: float, baseline_std: float) -> float:
    denom = max(float(baseline_std or 0.0), 1e-6)
    return round(abs(current_mean - baseline_mean) / denom, 3)


def _compute_psi(expected: list[float], actual: list[float], bins: int = 5) -> float | None:
    """Compute Population Stability Index (PSI) across quantile bins."""
    if len(expected) < 5 or len(actual) < 3:
        return None
    import numpy as np
    exp_arr = np.asarray(expected, dtype=float)
    act_arr = np.asarray(actual, dtype=float)
    quantiles = np.linspace(0.0, 100.0, bins + 1)
    edges = np.percentile(exp_arr, quantiles)
    edges[0] = -float("inf")
    edges[-1] = float("inf")
    # Deduplicate edges gracefully if constant distributions exist
    if len(set(edges[1:-1])) < 1:
        return 0.0
    exp_hist, _ = np.histogram(exp_arr, bins=edges)
    act_hist, _ = np.histogram(act_arr, bins=edges)
    exp_pct = np.clip(exp_hist / max(len(exp_arr), 1), 1e-4, 1.0)
    act_pct = np.clip(act_hist / max(len(act_arr), 1), 1e-4, 1.0)
    psi = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    return round(max(0.0, psi), 4)


def _compute_ks_two_sample(baseline: list[float], recent: list[float]) -> tuple[float | None, float | None]:
    """Two-sample Kolmogorov-Smirnov statistic & p-value."""
    if len(baseline) < 5 or len(recent) < 3:
        return None, None
    try:
        from scipy.stats import ks_2samp
        res = ks_2samp(baseline, recent)
        return round(float(res.statistic), 4), round(float(res.pvalue), 4)
    except Exception:
        return None, None


async def get_ml_monitoring_summary(org_id: str, db) -> dict[str, Any]:
    bundle, is_real = _get_active_bundle(org_id)
    delay_metrics = bundle.get("metrics", {})
    train_stats = delay_metrics.get("training_feature_stats") or {}

    total_anomalies = await db.anomalies.count_documents({"org_id": org_id})
    resolved_anomalies = await db.anomalies.count_documents({"org_id": org_id, "is_resolved": True})
    recon_feedback_count = await db.reconciliation_feedback.count_documents({"org_id": org_id})
    recon_accepted = await db.reconciliation_feedback.count_documents(
        {"org_id": org_id, "$or": [{"accepted": True}, {"decision": "ACCEPTED"}]}
    )
    recon_rejected = await db.reconciliation_feedback.count_documents(
        {"org_id": org_id, "$or": [{"accepted": False}, {"decision": "REJECTED"}]}
    )
    latest_forecast = await db.forecasts.find_one({"org_id": org_id}, sort=[("created_at", -1)])
    forecast_meta = (latest_forecast or {}).get("data", {}).get("model_metadata") or {}
    registry_runs = await db.ml_model_registry.count_documents({"org_id": org_id})
    latest_registry = await db.ml_model_registry.find_one({"org_id": org_id}, sort=[("created_at", -1)])

    # ── Data Drift: Open Invoices vs Training Feature Distribution ───────────
    open_amounts: list[float] = []
    open_terms: list[float] = []
    async for inv in db.biz_invoices.find(
        {"org_id": org_id, "status": {"$in": ["SENT", "PARTIALLY_PAID", "OVERDUE"]}}
    ).limit(300):
        amt = float(inv.get("total_amount", inv.get("amount_due", 0.0)) or 0.0)
        if amt > 0:
            open_amounts.append(amt)
        iss = _parse_dt(inv.get("issue_date"))
        due = _parse_dt(inv.get("due_date"))
        if iss and due:
            open_terms.append(max(1.0, float((due - iss).days)))

    paid_delay_records: list[tuple[datetime, float]] = []
    paid_amounts: list[float] = []
    async for inv in db.biz_invoices.find({"org_id": org_id, "status": "PAID"}).sort("updated_at", 1).limit(300):
        amt = float(inv.get("total_amount", 0.0) or 0.0)
        if amt > 0:
            paid_amounts.append(amt)
        due = _parse_dt(inv.get("due_date"))
        payments = inv.get("payments") or []
        paid_dt = _parse_dt(payments[-1].get("payment_date")) if payments else _parse_dt(inv.get("updated_at"))
        if due and paid_dt:
            paid_delay_records.append((paid_dt, float((paid_dt - due).days)))

    paid_delay_records.sort(key=lambda item: item[0])
    paid_delays = [d for _, d in paid_delay_records]

    # Compare recent expenses (30d) vs prior 180d baseline for spending drift
    now = datetime.utcnow()
    d30 = now - timedelta(days=30)
    d210 = now - timedelta(days=210)
    recent_exp: list[float] = []
    base_exp: list[float] = []
    async for exp in db.biz_expenses.find(
        {"org_id": org_id, "status": {"$ne": "REJECTED"}, "date": {"$gte": d210}}
    ).limit(500):
        amt = float(exp.get("amount", 0.0) or 0.0)
        dt = _parse_dt(exp.get("date"))
        if amt <= 0 or dt is None:
            continue
        if dt >= d30:
            recent_exp.append(amt)
        else:
            base_exp.append(amt)

    drift_alerts: list[dict[str, Any]] = []

    inv_amt_z = None
    if open_amounts and train_stats.get("amount_mean"):
        cur_mean = sum(open_amounts) / len(open_amounts)
        inv_amt_z = _z_shift(cur_mean, train_stats["amount_mean"], train_stats.get("amount_std", cur_mean * 0.5))
        if inv_amt_z >= 2.0:
            drift_alerts.append({
                "type": "DATA_DRIFT",
                "metric": "invoice_amount_z_shift",
                "severity": "WARNING",
                "value": inv_amt_z,
                "threshold": 2.0,
                "message": f"Open invoice amount mean shifted by {inv_amt_z} std devs vs training baseline.",
            })

    exp_drift_z = None
    exp_psi = None
    exp_ks_stat, exp_ks_p = None, None
    if len(recent_exp) >= 3 and len(base_exp) >= 5:
        base_m = sum(base_exp) / len(base_exp)
        base_var = sum((x - base_m) ** 2 for x in base_exp) / len(base_exp)
        base_s = math.sqrt(base_var) if base_var > 0 else max(base_m * 0.25, 1.0)
        exp_drift_z = _z_shift(sum(recent_exp) / len(recent_exp), base_m, base_s)
        exp_psi = _compute_psi(base_exp, recent_exp)
        exp_ks_stat, exp_ks_p = _compute_ks_two_sample(base_exp, recent_exp)
        if exp_drift_z >= 2.0 or (exp_psi is not None and exp_psi >= 0.25) or (exp_ks_p is not None and exp_ks_p < 0.01):
            drift_alerts.append({
                "type": "DATA_DRIFT",
                "metric": "expense_distribution_drift",
                "severity": "HIGH" if (exp_psi is not None and exp_psi >= 0.4) else "WARNING",
                "value": exp_psi if exp_psi is not None else exp_drift_z,
                "threshold": 0.25 if exp_psi is not None else 2.0,
                "message": (
                    f"Recent 30d expense distribution shifted vs 180d history "
                    f"(z={exp_drift_z}, PSI={exp_psi}, KS_p={exp_ks_p})."
                ),
            })

    inv_psi = _compute_psi(paid_amounts, open_amounts) if (paid_amounts and open_amounts) else None

    # ── Concept / Performance Drift ──────────────────────────────────────────
    delay_shift_days = None
    if paid_delays and train_stats.get("delay_mean") is not None:
        recent_delay_mean = sum(paid_delays[-10:]) / len(paid_delays[-10:])
        delay_shift_days = round(abs(recent_delay_mean - float(train_stats["delay_mean"])), 2)
        if delay_shift_days >= 5.0 and len(paid_delays) >= 10:
            drift_alerts.append({
                "type": "CONCEPT_DRIFT",
                "metric": "recent_payment_delay_shift_days",
                "severity": "HIGH",
                "value": delay_shift_days,
                "threshold": 5.0,
                "message": f"Recent customer payment delay drifted by {delay_shift_days} days from model baseline.",
            })

    recon_acceptance_rate = (
        round((recon_accepted / recon_feedback_count) * 100.0, 1)
        if recon_feedback_count > 0
        else None
    )
    if recon_feedback_count >= 5 and recon_acceptance_rate is not None and recon_acceptance_rate < 65.0:
        drift_alerts.append({
            "type": "CONCEPT_DRIFT",
            "metric": "reconciliation_acceptance_rate_pct",
            "severity": "WARNING",
            "value": recon_acceptance_rate,
            "threshold": 65.0,
            "message": f"Reconciliation suggestion acceptance dropped to {recon_acceptance_rate}%.",
        })

    # ── Model Lifecycle State ────────────────────────────────────────────────
    prod_active = bool(is_real and delay_metrics.get("production_activated"))
    paid_count = len(paid_delays) if paid_delays else len(paid_amounts)
    retrain_recommended = bool(
        (not prod_active and paid_count >= 20)
        or any(a["severity"] in ("HIGH", "WARNING") for a in drift_alerts)
    )
    if not prod_active:
        lifecycle_stage = "SYNTHETIC_PREVIEW_ONLY"
    elif retrain_recommended:
        lifecycle_stage = "RETRAIN_RECOMMENDED"
    else:
        lifecycle_stage = "PRODUCTION_HEALTHY"

    return {
        "org_id": org_id,
        "checked_at": now.isoformat(),
        "invoice_delay_model": {
            "model_version": delay_metrics.get("model_version"),
            "training_source": delay_metrics.get("training_source"),
            "production_activated": prod_active,
            "holdout_mae_days": delay_metrics.get("holdout_mae_days"),
            "baseline_median_mae_days": delay_metrics.get("baseline_median_mae_days"),
            "late_roc_auc": delay_metrics.get("late_roc_auc"),
            "org_registry_train_count": registry_runs,
            "org_paid_invoices_available": paid_count,
        },
        "forecasting_monitor": {
            "selected_revenue_model": forecast_meta.get("revenue_model"),
            "revenue_backtest_mae": forecast_meta.get("revenue_backtest_mae"),
            "selected_expense_model": forecast_meta.get("expense_model"),
            "expense_backtest_mae": forecast_meta.get("expense_backtest_mae"),
        },
        "anomaly_monitor": {
            "total_flagged": total_anomalies,
            "resolved": resolved_anomalies,
            "unresolved": total_anomalies - resolved_anomalies,
            "resolution_rate_pct": round((resolved_anomalies / total_anomalies) * 100, 1) if total_anomalies > 0 else 100.0,
        },
        "reconciliation_feedback_count": recon_feedback_count,
        "reconciliation_acceptance_rate_pct": recon_acceptance_rate,
        "reconciliation_rejected_count": recon_rejected,
        "drift_monitor": {
            "status": "DRIFT_DETECTED" if drift_alerts else "STABLE",
            "invoice_amount_z_shift": inv_amt_z,
            "invoice_amount_psi": inv_psi,
            "expense_amount_z_shift": exp_drift_z,
            "expense_amount_psi": exp_psi,
            "expense_ks_stat": exp_ks_stat,
            "expense_ks_pvalue": exp_ks_p,
            "recent_payment_delay_shift_days": delay_shift_days,
            "alerts": drift_alerts,
        },
        "ml_subsystems": {
            "budget_overrun_forecaster": "ridge-pace-v1",
            "credit_scorer_individual": "gbdt-credit-v2 (synthetic_calibration)",
            "credit_risk_business": "gbdt-sme-risk-v2 (synthetic_sme_calibration)",
            "portfolio_risk": "hrp-cluster-var-v1",
            "emergency_buffer": "volatility-bootstrap-buffer-v1",
            "customer_segmentation": "kmeans-rfm-delay-v1",
            "reconciliation_ranker": "tfidf-logreg-recon-v2",
            "duplicate_detector": "tfidf-dedup-v1",
            "jarvis_semantic_router": "tfidf-intent-logreg-v1",
        },
        "model_lifecycle": {
            "stage": lifecycle_stage,
            "retrain_recommended": retrain_recommended,
            "latest_registry_trained_at": (
                latest_registry["created_at"].isoformat()
                if latest_registry and latest_registry.get("created_at")
                else None
            ),
        },
    }
