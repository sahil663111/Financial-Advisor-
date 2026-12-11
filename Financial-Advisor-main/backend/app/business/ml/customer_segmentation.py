"""
Customer Payment Behavior Segmentation & Revenue Concentration Analysis.

Uses StandardScaler + KMeans clustering over RFM and receivables payment-delay
features to segment B2B customers into FAST_PAYER, SLOW_RELIABLE, or HIGH_DELAY_RISK
and computes Herfindahl-Hirschman revenue concentration (HHI).
"""
from datetime import datetime
from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler


def _parse_dt(val: Any) -> datetime | None:
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None
    return None


async def segment_customers(org_id: str, db) -> dict[str, Any]:
    now = datetime.utcnow()
    customers: dict[str, dict[str, Any]] = {}
    async for c in db.biz_customers.find({"org_id": org_id, "is_active": True}).limit(500):
        cid = str(c["_id"])
        customers[cid] = {
            "customer_id": cid,
            "customer_name": c.get("name", "Customer"),
            "invoice_count": 0,
            "total_invoiced": 0.0,
            "total_paid": 0.0,
            "outstanding_amount": 0.0,
            "overdue_count": 0,
            "delays": [],
            "last_invoice_dt": None,
        }

    async for inv in db.biz_invoices.find({"org_id": org_id, "status": {"$ne": "CANCELLED"}}).limit(1000):
        cid = str(inv.get("customer_id") or "")
        if cid not in customers:
            customers[cid] = {
                "customer_id": cid or "unknown",
                "customer_name": inv.get("customer_name", "Customer"),
                "invoice_count": 0,
                "total_invoiced": 0.0,
                "total_paid": 0.0,
                "outstanding_amount": 0.0,
                "overdue_count": 0,
                "delays": [],
                "last_invoice_dt": None,
            }
        rec = customers[cid]
        total_amt = float(inv.get("total_amount", 0.0) or 0.0)
        paid_amt = float(inv.get("amount_paid", 0.0) or 0.0)
        due_amt = float(inv.get("amount_due", max(0.0, total_amt - paid_amt)) or 0.0)
        rec["invoice_count"] += 1
        rec["total_invoiced"] += total_amt
        rec["total_paid"] += paid_amt
        rec["outstanding_amount"] += max(0.0, due_amt)

        iss_dt = _parse_dt(inv.get("issue_date"))
        if iss_dt and (rec["last_invoice_dt"] is None or iss_dt > rec["last_invoice_dt"]):
            rec["last_invoice_dt"] = iss_dt

        due_dt = _parse_dt(inv.get("due_date"))
        status = str(inv.get("status") or "")
        if status == "PAID":
            payments = inv.get("payments") or []
            p_dt = _parse_dt(payments[-1].get("payment_date")) if payments else _parse_dt(inv.get("updated_at"))
            if due_dt and p_dt:
                delay = float((p_dt - due_dt).days)
                rec["delays"].append(delay)
                if delay > 3:
                    rec["overdue_count"] += 1
        elif due_dt and due_dt < now:
            delay = float((now - due_dt).days)
            rec["delays"].append(delay)
            rec["overdue_count"] += 1

    active_rows = [r for r in customers.values() if r["invoice_count"] > 0 or r["total_invoiced"] > 0]
    if not active_rows:
        return {
            "model_version": "kmeans-rfm-delay-v1",
            "customer_count": 0,
            "segments": [],
            "concentration": {"hhi": 0.0, "top_customer_share_pct": 0.0, "concentration_risk": "NONE"},
            "alerts": ["Create client invoices to unlock customer payment-behavior clustering."],
        }

    total_rev = sum(r["total_invoiced"] for r in active_rows) or 1.0
    features = []
    for r in active_rows:
        avg_delay = float(np.mean(r["delays"])) if r["delays"] else 0.0
        late_rate = r["overdue_count"] / max(r["invoice_count"], 1)
        paid_ratio = r["total_paid"] / max(r["total_invoiced"], 1.0)
        recency = float((now - r["last_invoice_dt"]).days) if r["last_invoice_dt"] else 90.0
        r["avg_delay_days"] = round(avg_delay, 1)
        r["late_rate_pct"] = round(late_rate * 100.0, 1)
        r["revenue_share_pct"] = round((r["total_invoiced"] / total_rev) * 100.0, 1)
        features.append([r["total_invoiced"], paid_ratio, avg_delay, late_rate, recency])

    X = np.asarray(features, dtype=float)
    if len(active_rows) >= 3:
        Xs = StandardScaler().fit_transform(X)
        k = min(3, len(active_rows))
        km = KMeans(n_clusters=k, n_init=10, random_state=42)
        cluster_ids = km.fit_predict(Xs)
    else:
        cluster_ids = [0] * len(active_rows)

    segmented: list[dict[str, Any]] = []
    for r, cid in zip(active_rows, cluster_ids):
        if r["avg_delay_days"] >= 14 or r["late_rate_pct"] >= 50.0:
            label = "HIGH_DELAY_RISK"
        elif r["avg_delay_days"] <= 3 and r["late_rate_pct"] < 20.0:
            label = "FAST_PAYER"
        else:
            label = "SLOW_RELIABLE"
        segmented.append({
            "customer_id": r["customer_id"],
            "customer_name": r["customer_name"],
            "cluster_id": int(cid),
            "segment": label,
            "invoice_count": r["invoice_count"],
            "total_invoiced": round(r["total_invoiced"], 2),
            "outstanding_amount": round(r["outstanding_amount"], 2),
            "avg_delay_days": r["avg_delay_days"],
            "late_rate_pct": r["late_rate_pct"],
            "revenue_share_pct": r["revenue_share_pct"],
        })

    segmented.sort(key=lambda s: (s["segment"] != "HIGH_DELAY_RISK", -s["total_invoiced"]))
    shares = np.array([r["total_invoiced"] / total_rev for r in active_rows], dtype=float)
    hhi = round(float(np.sum(shares ** 2)), 3)
    top_share = round(float(np.max(shares) * 100.0), 1)
    conc_risk = "HIGH" if (top_share >= 45.0 or hhi >= 0.35) else ("MODERATE" if top_share >= 25.0 else "LOW")

    alerts: list[str] = []
    high_risk_names = [s["customer_name"] for s in segmented if s["segment"] == "HIGH_DELAY_RISK"]
    if high_risk_names:
        alerts.append(f"High payment-delay risk detected for: {', '.join(high_risk_names[:4])}.")
    if conc_risk == "HIGH":
        alerts.append(f"Revenue concentration alert: top customer accounts for {top_share}% of invoiced sales (HHI {hhi}).")
    if not alerts:
        alerts.append("Customer receivables mix and payment punctuality look healthy.")

    return {
        "model_version": "kmeans-rfm-delay-v1",
        "customer_count": len(segmented),
        "segments": segmented,
        "concentration": {
            "hhi": hhi,
            "top_customer_share_pct": top_share,
            "concentration_risk": conc_risk,
        },
        "alerts": alerts,
    }
