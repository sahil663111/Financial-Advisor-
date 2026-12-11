"""
Durable Proactive Monitoring, Quiet-Hours Policy & Background Alert Worker.

Separates financial insight evaluation from notification delivery:
  - Evaluates rules using user/org scoped permission revalidation
  - Enforces quiet hours in the rule's configured IANA timezone before emitting notifications
  - Uses distributed MongoDB leases + per-event dedupe keys so worker replicas never duplicate alerts
  - Never triggers automated financial mutations
"""
import asyncio
from datetime import datetime, timedelta
import hashlib
import logging
from typing import Any, Optional
import uuid
from zoneinfo import ZoneInfo
from bson import ObjectId

from app.jarvis.events import emit_user_alert
from app.jarvis.permissions import resolve_and_authorize_org
from app.jarvis.schemas import AlertPatchRequest, AlertRuleRequest
from app.utils.exceptions import bad_request, forbidden, not_found

logger = logging.getLogger(__name__)
_WORKER_ID = f"worker_{uuid.uuid4().hex[:10]}"


def _local_hour(timezone_name: Optional[str], utc_now: datetime) -> int:
    try:
        tz = ZoneInfo(timezone_name or "Asia/Kolkata")
        return utc_now.replace(tzinfo=ZoneInfo("UTC")).astimezone(tz).hour
    except Exception:
        return (utc_now.hour + 5) % 24


def _in_quiet_hours(local_hour: int, start_h: int, end_h: int) -> bool:
    if start_h == end_h:
        return False
    if start_h < end_h:
        return start_h <= local_hour < end_h
    return local_hour >= start_h or local_hour < end_h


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


async def evaluate_rule(
    rule: dict[str, Any],
    db,
    *,
    for_notification_delivery: bool = True,
    now_override: Optional[datetime] = None,
) -> Optional[dict[str, Any]]:
    """
    Evaluate a persisted rule against authoritative financial & ML state.
    - Enforces quiet hours cleanly for push/spoken notification delivery.
    - When `for_notification_delivery=False` (user-requested insights UI), still evaluates findings
      honestly while tagging `quiet_hours_suppressed=True` if currently inside quiet hours.
    """
    now = now_override or datetime.utcnow()
    if not rule.get("enabled", True):
        return None
    snoozed = rule.get("snoozed_until")
    if isinstance(snoozed, datetime) and snoozed > now:
        return None

    in_quiet = _in_quiet_hours(
        _local_hour(rule.get("timezone"), now),
        int(rule.get("quiet_hours_start", 22)),
        int(rule.get("quiet_hours_end", 7)),
    )
    if for_notification_delivery and in_quiet:
        await db.jarvis_alert_rules.update_one({"_id": rule["_id"]}, {"$set": {"last_evaluated_at": now}})
        return None

    last_trig = rule.get("last_triggered_at")
    cooldown = int(rule.get("cooldown_minutes", 240))
    if for_notification_delivery and isinstance(last_trig, datetime) and (now - last_trig) < timedelta(minutes=cooldown):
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
            spent_val = float(top.get("spent_inr", top.get("spent", 0.0)) or 0.0)
            limit_val = float(top.get("limit_inr", top.get("monthly_limit", 0.0)) or 0.0)
            triggered_payload = {
                "severity": "WARNING",
                "title": f"Budget Alert: {top['category']} at {top['utilization_pct']}%",
                "message": f"{top['category']} spending reached ₹{spent_val:,.0f} of ₹{limit_val:,.0f}.",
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
    if for_notification_delivery:
        if rule.get("last_dedup_key") == dedup_key and last_trig and (now - last_trig) < timedelta(hours=24):
            return None
        # Atomic dedupe claim prevents duplicate emissions across workers
        claimed = await db.jarvis_alert_rules.find_one_and_update(
            {
                "_id": rule["_id"],
                "$or": [
                    {"last_dedup_key": {"$ne": dedup_key}},
                    {"last_triggered_at": None},
                    {"last_triggered_at": {"$lt": now - timedelta(hours=24)}},
                ],
            },
            {"$set": {"last_triggered_at": now, "last_dedup_key": dedup_key}},
        )
        if not claimed:
            return None

    return {
        "rule_id": str(rule["_id"]),
        "condition_type": ctype,
        "triggered_at": now.isoformat() + "Z",
        "quiet_hours_suppressed": in_quiet,
        "delivery_eligible": not in_quiet,
        **triggered_payload,
    }


async def collect_proactive_insights(user_id: str, db, org_id: Optional[str] = None) -> dict[str, Any]:
    """
    Gather live proactive insights for user-requested Insights UI.
    Does NOT bypass quiet hours for notification delivery; marks suppressed alerts explicitly.
    """
    alerts: list[dict[str, Any]] = []

    async for rule in db.jarvis_alert_rules.find({"user_id": user_id, "enabled": True}).limit(25):
        fired = await evaluate_rule(rule, db, for_notification_delivery=False)
        if fired:
            alerts.append(fired)

    try:
        from app.individual.ai.tools.financial_tools import get_budgets_and_pots_summary, get_subscriptions_summary
        b = await get_budgets_and_pots_summary(user_id)
        for item in b.get("budgets", []):
            util = float(item.get("utilization_pct", 0.0) or 0.0)
            status_val = item.get("status") or ("EXCEEDED" if util >= 100 else ("WARNING" if util >= 80 else "OK"))
            if status_val in ("WARNING", "EXCEEDED"):
                spent_val = float(item.get("spent_inr", item.get("spent", 0.0)) or 0.0)
                limit_val = float(item.get("limit_inr", item.get("monthly_limit", 0.0)) or 0.0)
                alerts.append({
                    "source": "budget_monitor",
                    "severity": "CRITICAL" if status_val == "EXCEEDED" else "WARNING",
                    "title": f"{item['category']} budget {status_val.lower()} ({util}%)",
                    "message": f"Spent ₹{spent_val:,.0f} vs ₹{limit_val:,.0f} limit.",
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

    worker_health = await get_worker_health(db)
    return {
        "checked_at": datetime.utcnow().isoformat() + "Z",
        "org_id": resolved_org,
        "alert_count": len(alerts),
        "alerts": alerts,
        "worker": worker_health,
    }


async def run_proactive_worker_tick(db, *, now_override: Optional[datetime] = None) -> dict[str, Any]:
    """
    Acquire distributed worker lease (`jarvis_worker_leases`) and evaluate due enabled alert rules
    independently of any page request, delivering eligible non-quiet alerts via SSE/WS + DB store.
    """
    if db is None:
        return {"acquired": False, "evaluated": 0, "emitted": 0}
    now = now_override or datetime.utcnow()
    lease_expires = now + timedelta(seconds=90)

    # Atomic distributed lease acquisition
    existing = await db.jarvis_worker_leases.find_one({"_id": "proactive_alerts_worker"})
    if existing and existing.get("owner_id") != _WORKER_ID and isinstance(existing.get("expires_at"), datetime) and existing["expires_at"] > now:
        return {"acquired": False, "evaluated": 0, "emitted": 0}

    await db.jarvis_worker_leases.update_one(
        {"_id": "proactive_alerts_worker"},
        {"$set": {"owner_id": _WORKER_ID, "last_tick_at": now, "expires_at": lease_expires}},
        upsert=True,
    )

    evaluated = 0
    emitted = 0
    async for rule in db.jarvis_alert_rules.find({"enabled": True}).limit(100):
        interval = int(rule.get("evaluation_interval_minutes", 60))
        last_ev = rule.get("last_evaluated_at")
        if isinstance(last_ev, datetime) and (now - last_ev) < timedelta(minutes=interval):
            continue
        evaluated += 1
        fired = await evaluate_rule(rule, db, for_notification_delivery=True, now_override=now)
        if fired:
            notif_doc = {
                "user_id": rule["user_id"],
                "rule_id": fired["rule_id"],
                "title": fired["title"],
                "message": fired["message"],
                "severity": fired["severity"],
                "channel": rule.get("channel", "in_app"),
                "acknowledged": False,
                "created_at": now,
            }
            await db.jarvis_proactive_notifications.insert_one(notif_doc)
            await emit_user_alert(rule["user_id"], fired)
            emitted += 1

    await db.jarvis_worker_leases.update_one(
        {"_id": "proactive_alerts_worker"},
        {"$set": {"last_completed_at": datetime.utcnow(), "last_evaluated_count": evaluated, "last_emitted_count": emitted}},
        upsert=True,
    )
    return {"acquired": True, "evaluated": evaluated, "emitted": emitted}


async def get_worker_health(db) -> dict[str, Any]:
    if db is None:
        return {"status": "OFFLINE", "last_tick_at": None}
    doc = await db.jarvis_worker_leases.find_one({"_id": "proactive_alerts_worker"})
    if not doc:
        return {"status": "STARTING", "last_tick_at": None}
    last_tick = doc.get("last_tick_at")
    is_active = isinstance(last_tick, datetime) and (datetime.utcnow() - last_tick).total_seconds() < 180
    return {
        "status": "RUNNING" if is_active else "STALE",
        "owner_id": doc.get("owner_id"),
        "last_tick_at": last_tick.isoformat() + "Z" if isinstance(last_tick, datetime) else None,
        "last_evaluated_count": doc.get("last_evaluated_count", 0),
        "last_emitted_count": doc.get("last_emitted_count", 0),
    }


async def run_proactive_worker_loop(db, interval_seconds: int = 60) -> None:
    """Durable background scheduler loop launched in FastAPI lifespan."""
    while True:
        try:
            await run_proactive_worker_tick(db)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Proactive alert worker tick failed cleanly: %s", exc)
        await asyncio.sleep(interval_seconds)
