"""
Invoice Payment-Delay & Overdue Prediction Service.
Predicts expected payment delay and late-payment probability for open invoices,
respecting strict safeguards between synthetic demonstration models and
real organization-trained models.
"""
from datetime import datetime, timedelta
import math
from typing import Any, Optional
import pandas as pd

from app.ml.invoice_delay.model import (
    load_synthetic_artifact,
    predict_invoice_delay,
    train_and_evaluate,
    generate_synthetic_invoices,
    save_synthetic_artifact,
)
from app.utils.exceptions import bad_request


# Cache org-trained bundles in memory keyed by org_id
_ORG_MODEL_CACHE: dict[str, dict[str, Any]] = {}


def _parse_dt(val) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None
    return None


def _build_customer_history_stats(paid_invoices: list[dict]) -> dict[str, dict[str, float]]:
    stats: dict[str, list[float]] = {}
    for inv in paid_invoices:
        cid = str(inv.get("customer_id", ""))
        due_dt = _parse_dt(inv.get("due_date"))
        payments = inv.get("payments") or []
        paid_dt = _parse_dt(payments[-1].get("payment_date")) if payments else _parse_dt(inv.get("updated_at"))
        if due_dt and paid_dt:
            delay = float((paid_dt - due_dt).days)
            stats.setdefault(cid, []).append(delay)

    summary = {}
    for cid, delays in stats.items():
        summary[cid] = {
            "avg_delay": sum(delays) / len(delays),
            "late_rate": sum(1 for d in delays if d > 0) / len(delays),
            "count": float(len(delays)),
        }
    return summary


async def train_org_invoice_delay_model(org_id: str, db) -> dict[str, Any]:
    """
    Train a real-data invoice delay model for this organization using PAID invoices.
    Requires at least 20 paid invoices with payment dates.
    """
    paid_invoices = [
        doc async for doc in db.biz_invoices.find({
            "org_id": org_id,
            "status": "PAID",
        }).sort("issue_date", 1)
    ]

    rows = []
    cust_delays: dict[str, list[float]] = {}

    for inv in paid_invoices:
        issue_dt = _parse_dt(inv.get("issue_date"))
        due_dt = _parse_dt(inv.get("due_date"))
        payments = inv.get("payments") or []
        paid_dt = _parse_dt(payments[-1].get("payment_date")) if payments else _parse_dt(inv.get("updated_at"))
        if not (issue_dt and due_dt and paid_dt):
            continue

        cid = str(inv.get("customer_id", ""))
        terms = max(1.0, float((due_dt - issue_dt).days or 30))
        amount = float(inv.get("total_amount", 0.0) or 0.0)
        subtotal = float(inv.get("subtotal", 0.0) or 0.0)
        gst_pct = round((float(inv.get("total_gst", 0.0) or 0.0) / subtotal * 100), 1) if subtotal > 0 else 18.0
        line_count = float(len(inv.get("items") or [1]))
        hist = cust_delays.get(cid, [])

        delay_days = float((paid_dt - due_dt).days)
        rows.append({
            "invoice_id": str(inv["_id"]),
            "customer_id": cid,
            "issue_date": issue_dt,
            "due_date": due_dt,
            "paid_date": paid_dt,
            "amount": amount,
            "log_amount": math.log1p(max(amount, 0.0)),
            "payment_terms_days": terms,
            "gst_pct": gst_pct,
            "line_item_count": line_count,
            "issue_month": float(issue_dt.month),
            "is_quarter_end": 1.0 if issue_dt.month in (3, 6, 9, 12) else 0.0,
            "customer_hist_avg_delay": float(sum(hist) / len(hist)) if hist else 0.0,
            "customer_hist_late_rate": float(sum(1 for d in hist if d > 0) / len(hist)) if hist else 0.25,
            "customer_invoice_count": float(len(hist)),
            "delay_days": delay_days,
            "is_late": 1 if delay_days > 0 else 0,
        })
        cust_delays.setdefault(cid, []).append(delay_days)

    if len(rows) < 20:
        raise bad_request(
            f"At least 20 paid invoices with payment dates are required to train a real organization model "
            f"(found {len(rows)}). Synthetic demonstration model remains active for preview only."
        )

    df = pd.DataFrame(rows)
    bundle, metrics = train_and_evaluate(
        df,
        training_source="organization_real_history",
        production_activated=True,
    )
    _ORG_MODEL_CACHE[org_id] = bundle

    await db.ml_model_registry.insert_one({
        "org_id": org_id,
        "model_name": metrics["model_name"],
        "metrics": metrics,
        "created_at": datetime.utcnow(),
    })
    return metrics


def _get_active_bundle(org_id: str) -> tuple[dict[str, Any], bool]:
    """Return (model_bundle, is_production_real_model)."""
    if org_id in _ORG_MODEL_CACHE:
        return _ORG_MODEL_CACHE[org_id], True

    bundle = load_synthetic_artifact()
    if bundle is None:
        df = generate_synthetic_invoices(n=900, seed=42)
        bundle, metrics = train_and_evaluate(df, training_source="synthetic", production_activated=False)
        save_synthetic_artifact(bundle, metrics)
    return bundle, False


async def predict_open_invoices(org_id: str, db) -> dict[str, Any]:
    """
    Predict expected payment delays & overdue risk for all open invoices
    (SENT, PARTIALLY_PAID, OVERDUE).
    """
    bundle, is_prod_real = _get_active_bundle(org_id)
    metrics = bundle["metrics"]

    paid_invoices = [
        doc async for doc in db.biz_invoices.find({
            "org_id": org_id,
            "status": "PAID",
        })
    ]
    cust_stats = _build_customer_history_stats(paid_invoices)

    open_invoices = [
        doc async for doc in db.biz_invoices.find({
            "org_id": org_id,
            "status": {"$in": ["SENT", "PARTIALLY_PAID", "OVERDUE"]},
        }).sort("due_date", 1)
    ]

    now = datetime.utcnow()
    predictions = []
    total_at_risk_amount = 0.0
    weighted_delay_sum = 0.0
    total_open_amount = 0.0

    for inv in open_invoices:
        issue_dt = _parse_dt(inv.get("issue_date")) or now
        due_dt = _parse_dt(inv.get("due_date")) or (issue_dt + timedelta(days=30))
        terms = max(1.0, float((due_dt - issue_dt).days or 30))
        amount_due = float(inv.get("amount_due", inv.get("total_amount", 0.0)) or 0.0)
        total_amount = float(inv.get("total_amount", amount_due) or 0.0)
        subtotal = float(inv.get("subtotal", 0.0) or 0.0)
        gst_pct = round((float(inv.get("total_gst", 0.0) or 0.0) / subtotal * 100), 1) if subtotal > 0 else 18.0
        line_count = float(len(inv.get("items") or [1]))
        cid = str(inv.get("customer_id", ""))
        ch = cust_stats.get(cid, {"avg_delay": 0.0, "late_rate": 0.25, "count": 0.0})

        features = {
            "amount": total_amount,
            "log_amount": math.log1p(max(total_amount, 0.0)),
            "payment_terms_days": terms,
            "gst_pct": gst_pct,
            "line_item_count": line_count,
            "issue_month": float(issue_dt.month),
            "is_quarter_end": 1.0 if issue_dt.month in (3, 6, 9, 12) else 0.0,
            "customer_hist_avg_delay": ch["avg_delay"],
            "customer_hist_late_rate": ch["late_rate"],
            "customer_invoice_count": ch["count"],
        }
        pred = predict_invoice_delay(bundle, features)

        # If invoice is already overdue, floor predicted delay at current days overdue + 1
        days_past_due = max(0, (now - due_dt).days)
        effective_delay = max(pred["predicted_delay_days"], float(days_past_due + 1)) if days_past_due > 0 else pred["predicted_delay_days"]
        expected_cash_date = due_dt + timedelta(days=effective_delay)

        risk_tier = pred["risk_tier"]
        if days_past_due >= 15:
            risk_tier = "HIGH"

        if risk_tier == "HIGH":
            total_at_risk_amount += amount_due
        total_open_amount += amount_due
        weighted_delay_sum += effective_delay * amount_due

        predictions.append({
            "invoice_id": str(inv["_id"]),
            "invoice_number": inv.get("invoice_number"),
            "customer_id": cid,
            "customer_name": inv.get("customer_name"),
            "status": inv.get("status"),
            "amount_due": round(amount_due, 2),
            "due_date": due_dt.isoformat(),
            "days_past_due": days_past_due,
            "predicted_delay_days": round(effective_delay, 1),
            "late_probability": pred["late_probability"],
            "risk_tier": risk_tier,
            "expected_collection_date": expected_cash_date.isoformat(),
        })

    avg_weighted_delay = round(weighted_delay_sum / total_open_amount, 1) if total_open_amount > 0 else 0.0

    return {
        "open_invoice_count": len(predictions),
        "total_open_receivables": round(total_open_amount, 2),
        "high_risk_receivables": round(total_at_risk_amount, 2),
        "weighted_avg_predicted_delay_days": avg_weighted_delay,
        "predictions": predictions,
        "model_info": {
            **metrics,
            "is_production_real_model": is_prod_real,
            "org_paid_invoices_available": len(paid_invoices),
        },
    }
