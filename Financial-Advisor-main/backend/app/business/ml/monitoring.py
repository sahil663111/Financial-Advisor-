"""
ML & Decision-Intelligence Monitoring Service.
Tracks model versions, training sources, invoice-delay metrics, anomaly rates,
reconciliation feedback counts, and forecast backtest quality per organization.
"""
from datetime import datetime
from typing import Any

from app.business.ml.invoice_delay_service import _get_active_bundle


async def get_ml_monitoring_summary(org_id: str, db) -> dict[str, Any]:
    bundle, is_real = _get_active_bundle(org_id)
    delay_metrics = bundle.get("metrics", {})

    total_anomalies = await db.anomalies.count_documents({"org_id": org_id})
    resolved_anomalies = await db.anomalies.count_documents({"org_id": org_id, "is_resolved": True})
    recon_feedback_count = await db.reconciliation_feedback.count_documents({"org_id": org_id})
    latest_forecast = await db.forecasts.find_one({"org_id": org_id}, sort=[("created_at", -1)])
    forecast_meta = (latest_forecast or {}).get("data", {}).get("model_metadata") or {}

    registry_runs = await db.ml_model_registry.count_documents({"org_id": org_id})

    return {
        "org_id": org_id,
        "checked_at": datetime.utcnow().isoformat(),
        "invoice_delay_model": {
            "model_version": delay_metrics.get("model_version"),
            "training_source": delay_metrics.get("training_source"),
            "production_activated": bool(is_real and delay_metrics.get("production_activated")),
            "holdout_mae_days": delay_metrics.get("holdout_mae_days"),
            "baseline_median_mae_days": delay_metrics.get("baseline_median_mae_days"),
            "late_roc_auc": delay_metrics.get("late_roc_auc"),
            "org_registry_train_count": registry_runs,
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
    }
