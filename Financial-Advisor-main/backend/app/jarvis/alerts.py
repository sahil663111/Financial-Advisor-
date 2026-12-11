"""
Durable Proactive Monitoring & Alert Rules Engine.

Evaluates user-authorized alert rules against live domain & ML services with:
  - Per-rule cooldown & deduplication keys (hysteresis)
  - Quiet-hours suppression
  - Never triggers automated financial mutations
"""
from datetime import datetime, timedelta
import hashlib
from typing import Any, Optional
from bson import ObjectId

from app.jarvis.schemas import AlertPatchRequest, AlertRuleRequest
from app.jarvis.permissions import resolve_and_authorize_org
from app.utils.exceptions import bad_request, forbidden, not_found


async def create_alert_rule(user_id: str, req: AlertRuleRequest, db) -> dict[str, Any]:
    now = datetime.utcnow()
    org_id = req.org_id
    if req.condition_type in ("LOW_CASH_RUNWAY", "EXPENSE_ANOMALY", "INVOICE_DELAY_RISK", "ML_DRIFT"):
        resolved_org, _, err = await resolve_and_authorize_org(user_id, org_id, "read", db)
        if err or not resolved_org:
            raise bad_request(f"Authorized business organization required for {req.condition_type} ({err}).")
        org_id = resolved_org

    doc = {
        "user_id": user_id,
        "org_id": org_id,
        "name": req.name,
        "condition_type": req.condition_type,
        "threshold": float(req.threshold),
        "evaluation_interval_minutes": int(req.evaluation_interval_minutes),
        "quiet_hours_start": int(req.quiet_hours_start),
        "quiet_hours_end": int(req.quiet_hours_end),
        "timezone": req.timezone,
        "cooldown_minutes": int(req.cooldown_minutes),
        "channel": req.channel,
        "enabled": bool(req.enabled),
        "last_evaluated_at": None,
        "last_triggered_at": None,
        "last_dedup_key": None,
        "snoozed_until": None,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.jarvis_alert_rules.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


async def patch_alert_rule(user_id: str, alert_id: str, req: AlertPatchRequest, db) -> dict[str, Any]:
    if not ObjectId.is_valid(alert_id):
        raise bad_request("Invalid alert ID")
    existing = await db.jarvis_alert_rules.find_one({"_id": ObjectId(alert_id)})
    if not existing:
        raise not_found("Alert rule")
    if existing.get("user_id") != user_id:
        raise forbidden()

    updates: dict[str, Any] = {"updated_at": datetime.utcnow()}
    if req.enabled is not None:
        updates["enabled"] = req.enabled
    if req.threshold is not None:
        updates["threshold"] = float(req.threshold)
    if req.evaluation_interval_minutes is not None:
        updates["evaluation_interval_minutes"] = int(req.evaluation_interval_minutes)
    if req.snooze_minutes is not None:
        updates["snoozed_until"] = datetime.utcnow() + timedelta(minutes=req.snooze_minutes)

    await db.jarvis_alert_rules.update_one({"_id": ObjectId(alert_id), "user_id": user_id}, {"$set": updates})
    doc = await db.jarvis_alert_rules.find_one({"_id": ObjectId(alert_id)})
    doc["id"] = str(doc.pop("_id"))
    return doc


async def delete_alert_rule(user_id: str, alert_id: str, db) -> dict[str, Any]:
    if not ObjectId.is_valid(alert_id):
        raise bad_request("Invalid alert ID")
    res = await db.jarvis_alert_rules.delete_one({"_id": ObjectId(alert_id), "user_id": user_id})
    if res.deleted_count == 0:
        raise not_found("Alert rule")
    return {"deleted": True, "id": alert_id}


def _in_quiet_hours(now_hour: int, start_h: int, end_h: int) -> bool:
    if start_h == end_h:
        return False
    if start_h < end_h:
        return start_h <= now_hour < end_h
    return now_hour >= start_h or now_hour < end_h


async def evaluate_rule(rule: dict[str, Any], db, ignore_quiet_hours: bool = False) -> Optional[dict[str, Any]]:
    """Evaluate a single persisted rule against real financial & ML state."""
    now = datetime.utcnow()
    if not rule.get("enabled", True):
        return None
    snoozed = rule.get("snoozed_until")
    if isinstance(snoozed, datetime) and snoozed > now:
        return None
    last_trig = rule.get("last_triggered_at")
    cooldown = int(rule.get("cooldown_minutes", 240))
    if isinstance(last_trig, datetime) and (now - last_trig) < timedelta(minutes=cooldown):
        return None
    if not ignore_quiet_hours and _in_quiet_hours(now.hour, int(rule.get("quiet_hours_start", 22)), int(rule.get("quiet_hours_end", 7))):
        return None

    uid = rule["user_id"]
    org_id = rule.get("org_id")
    ctype = rule["condition_type"]
    threshold = float(rule.get("threshold", 0.0))

    triggered_payload: Optional[dict[str, Any]] = None

    if ctype == "LOW_CASH_RUNWAY" and org_id:
        resolved_org, _, err = await resolve_and_authorize_org(uid, org_id, "read", db)
        if resolved_org and not err:
            from app.business.finance.cashflow_service import get_cash_metrics
            m = await get_cash_metrics(resolved_org, db)
            rw = m.get("runway_months")
            if rw is not None and float(rw) < threshold:
                triggered_payload = {
                    "severity": "CRITICAL",
                    "title": f"Low Cash Runway Alert ({rw} months)",
                    "message": f"Organization cash runway dropped to {rw} months (below your {threshold} month threshold). Cash balance: ₹{m.get('cash_balance', 0):,.0f}.",
                    "metric_value": float(rw),
                    "deterministic": True,
                }
    elif ctype == "BUDGET_UTILIZATION":
        from app.individual.ai.tools.financial_tools import get_budgets_and_pots_summary
        bdata = await get_budgets_and_pots_summary(uid)
        hot = [b for b in bdata.get("budgets", []) if float(b.get("utilization_pct", 0.0)) >= threshold]
        if hot:
            top = hot[0]
            triggered_payload = {
                "severity": "WARNING",
                "title": f"Budget Alert: {top['category']} at {top['utilization_pct']}%",
                "message": f"{top['category']} spending reached ₹{top['spent']:,.0f} of ₹{top['monthly_limit']:,.0f}.",
                "metric_value": float(top["utilization_pct"]),
                "deterministic": True,
            }
    elif ctype == "INVOICE_DELAY_RISK" and org_id:
        resolved_org, _, err = await resolve_and_authorize_org(uid, org_id, "read", db)
        if resolved_org and not err:
            from app.business.ml.invoice_delay_service import predict_open_invoices
            pred = await predict_open_invoices(resolved_org, db)
            high_risk = float(pred.get("high_risk_receivables", 0.0) or 0.0)
            if high_risk >= threshold and high_risk > 0:
                triggered_payload = {
                    "severity": "WARNING",
                    "title": f"High-Risk Receivables: ₹{high_risk:,.0f}",
                    "message": f"Invoice payment-delay model flagged ₹{high_risk:,.0f} at high overdue risk (source: {pred['model_info'].get('training_source')}).",
                    "metric_value": high_risk,
                    "deterministic": False,
                }
    elif ctype == "SUBSCRIPTION_DUE":
        from app.individual.ai.tools.financial_tools import get_subscriptions_summary
        sdata = await get_subscriptions_summary(uid)
        cnt = int(sdata.get("upcoming_7_days_count", 0) or 0)
        if cnt >= max(1.0, threshold):
            triggered_payload = {
                "severity": "INFO",
                "title": f"{cnt} Subscription(s) Due Within 7 Days",
                "message": f"Upcoming recurring renewals total ₹{sdata.get('upcoming_7_days_amount', 0):,.0f}.",
                "metric_value": float(cnt),
                "deterministic": True,
            }
    elif ctype == "ML_DRIFT" and org_id:
        resolved_org, _, err = await resolve_and_authorize_org(uid, org_id, "access_ai_cfo", db)
        if resolved_org and not err:
            from app.business.ml.monitoring import get_ml_monitoring_summary
            mon = await get_ml_monitoring_summary(resolved_org, db)
            if mon["drift_monitor"]["status"] == "DRIFT_DETECTED":
                triggered_payload = {
                    "severity": "WARNING",
                    "title": "ML Model Drift Detected",
                    "message": f"{len(mon['drift_monitor']['alerts'])} drift alert(s) detected; retraining recommended.",
                    "metric_value": float(len(mon["drift_monitor"]["alerts"])),
                    "deterministic": False,
                }

    await db.jarvis_alert_rules.update_one(
        {"_id": rule["_id"]},
        {"$set": {"last_evaluated_at": now}},
    )

    if not triggered_payload:
        return None

    dedup_raw = f"{rule['_id']}:{ctype}:{triggered_payload['metric_value']}"
    dedup_key = hashlib.sha256(dedup_raw.encode()).hexdigest()[:16]
    if rule.get("last_dedup_key") == dedup_key and last_trig and (now - last_trig) < timedelta(hours=24):
        return None

    await db.jarvis_alert_rules.update_one(
        {"_id": rule["_id"]},
        {"$set": {"last_triggered_at": now, "last_dedup_key": dedup_key}},
    )
    return {
        "rule_id": str(rule["_id"]),
        "condition_type": ctype,
        "triggered_at": now.isoformat() + "Z",
        **triggered_payload,
    }


async def collect_proactive_insights(user_id: str, db, org_id: Optional[str] = None) -> dict[str, Any]:
    """
    Gather live proactive alerts from persisted user rules + built-in financial/ML monitors.
    """
    alerts: list[dict[str, Any]] = []

    # 1. Evaluate user-configured durable rules
    async for rule in db.jarvis_alert_rules.find({"user_id": user_id, "enabled": True}).limit(25):
        fired = await evaluate_rule(rule, db, ignore_quiet_hours=True)
        if fired:
            alerts.append(fired)

    # 2. Passive individual health signals (budgets, upcoming bills, recurring price hikes)
    try:
        from app.individual.ai.tools.financial_tools import get_budgets_and_pots_summary, get_subscriptions_summary
        b = await get_budgets_and_pots_summary(user_id)
        for item in b.get("budgets", []):
            if item.get("status") in ("WARNING", "EXCEEDED"):
                alerts.append({
                    "source": "budget_monitor",
                    "severity": "CRITICAL" if item["status"] == "EXCEEDED" else "WARNING",
                    "title": f"{item['category']} budget {item['status'].lower()} ({item['utilization_pct']}%)",
                    "message": f"Spent ₹{item['spent']:,.0f} vs ₹{item['monthly_limit']:,.0f} limit.",
                    "deterministic": True,
                })
        s = await get_subscriptions_summary(user_id)
        if s.get("upcoming_7_days_count", 0) > 0:
            alerts.append({
                "source": "subscription_monitor",
                "severity": "INFO",
                "title": f"{s['upcoming_7_days_count']} bill(s) due within 7 days",
                "message": f"Upcoming total: ₹{s.get('upcoming_7_days_amount', 0):,.0f}.",
                "deterministic": True,
            })
    except Exception:
        pass

    # 3. Authorized business signals (runway, invoice delays, anomalies)
    resolved_org, _, err = await resolve_and_authorize_org(user_id, org_id, "read", db)
    if resolved_org and not err:
        try:
            from app.business.ml.invoice_delay_service import predict_open_invoices
            from app.business.ml.anomaly_service import detect_expense_anomalies
            inv = await predict_open_invoices(resolved_org, db)
            if inv.get("high_risk_receivables", 0) > 0:
                alerts.append({
                    "source": "invoice_delay_ml",
                    "severity": "WARNING",
                    "title": f"High-Risk Receivables: ₹{inv['high_risk_receivables']:,.0f}",
                    "message": f"Weighted avg predicted delay: {inv.get('weighted_avg_predicted_delay_days', 0)}d (model: {inv['model_info'].get('training_source')}).",
                    "deterministic": False,
                })
            anoms = await detect_expense_anomalies(resolved_org, db, days_back=30)
            if anoms:
                alerts.append({
                    "source": "isolation_forest_anomaly",
                    "severity": "WARNING",
                    "title": f"{len(anoms)} unresolved business expense anomaly alert(s)",
                    "message": "Review flagged transactions in Business ML Intelligence.",
                    "deterministic": False,
                })
        except Exception:
            pass

    return {
        "checked_at": datetime.utcnow().isoformat() + "Z",
        "org_id": resolved_org,
        "alert_count": len(alerts),
        "alerts": alerts,
    }
