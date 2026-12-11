"""
Recurring Expense & Subscription Detector.
Identifies repeated merchants/descriptions, payment intervals, price drift,
and upcoming 30-day obligations for both household and business spending.
"""
from datetime import datetime, timedelta
import re
from statistics import median
from typing import Iterable, Optional


def _normalize_merchant(doc: dict) -> str:
    raw = (
        doc.get("merchant")
        or doc.get("vendor_name")
        or doc.get("description")
        or ""
    ).lower().strip()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", raw)
    tokens = [t for t in cleaned.split() if not t.isdigit() and len(t) > 1]
    return " ".join(tokens[:4]) if tokens else raw[:32]


def _classify_cadence(median_days: float) -> Optional[tuple[str, int]]:
    if 5 <= median_days <= 9:
        return ("WEEKLY", 7)
    if 12 <= median_days <= 17:
        return ("BIWEEKLY", 14)
    if 24 <= median_days <= 36:
        return ("MONTHLY", 30)
    if 80 <= median_days <= 100:
        return ("QUARTERLY", 90)
    if 340 <= median_days <= 390:
        return ("ANNUAL", 365)
    return None


def _parse_date(val) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None
    return None


def detect_recurring_expenses(expenses: Iterable[dict], reference_date: Optional[datetime] = None) -> dict:
    """
    Analyze historical expenses and return detected recurring obligations,
    price hikes, and 30-day projected upcoming recurring outflow.
    """
    now = reference_date or datetime.utcnow()
    groups: dict[str, list[dict]] = {}

    for doc in expenses:
        dt = _parse_date(doc.get("date"))
        amt = float(doc.get("amount", 0.0) or 0.0)
        if dt is None or amt <= 0:
            continue
        key = _normalize_merchant(doc)
        if not key:
            continue
        groups.setdefault(key, []).append({
            "date": dt,
            "amount": amt,
            "category": doc.get("category", "OTHER"),
            "label": doc.get("merchant") or doc.get("vendor_name") or doc.get("description") or key,
        })

    subscriptions = []
    upcoming_30d_total = 0.0
    monthly_equivalent_total = 0.0

    for key, items in groups.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda x: x["date"])
        deltas = [
            (items[i]["date"] - items[i - 1]["date"]).days
            for i in range(1, len(items))
            if (items[i]["date"] - items[i - 1]["date"]).days > 0
        ]
        if not deltas:
            continue

        med_interval = float(median(deltas))
        cadence_info = _classify_cadence(med_interval)
        if cadence_info is None:
            continue

        cadence, step_days = cadence_info
        amounts = [x["amount"] for x in items]
        latest_amt = amounts[-1]
        prev_amt = amounts[-2]
        med_amt = float(median(amounts))

        # Check amount stability (CV or price hike)
        max_dev = max(abs(a - med_amt) / max(med_amt, 1.0) for a in amounts)
        if max_dev > 0.65:
            # Too erratic to be a fixed/semi-fixed recurring charge
            continue

        price_change_pct = round(((latest_amt - prev_amt) / prev_amt) * 100, 1) if prev_amt > 0 else 0.0
        price_hike_detected = price_change_pct >= 5.0

        last_date = items[-1]["date"]
        next_due = last_date + timedelta(days=step_days)
        while next_due < now - timedelta(days=3):
            next_due += timedelta(days=step_days)

        due_in_days = (next_due - now).days
        if 0 <= due_in_days <= 30:
            upcoming_30d_total += latest_amt

        monthly_factor = 30.0 / step_days
        monthly_equivalent_total += latest_amt * monthly_factor

        subscriptions.append({
            "merchant_key": key,
            "name": items[-1]["label"],
            "category": items[-1]["category"],
            "cadence": cadence,
            "median_interval_days": round(med_interval, 1),
            "occurrences": len(items),
            "latest_amount": round(latest_amt, 2),
            "median_amount": round(med_amt, 2),
            "monthly_equivalent": round(latest_amt * monthly_factor, 2),
            "last_paid_date": last_date.isoformat(),
            "next_expected_date": next_due.isoformat(),
            "due_in_days": due_in_days,
            "price_hike_detected": price_hike_detected,
            "price_change_pct": price_change_pct,
        })

    subscriptions.sort(key=lambda s: s["monthly_equivalent"], reverse=True)
    return {
        "recurring_items": subscriptions,
        "count": len(subscriptions),
        "monthly_recurring_commitment": round(monthly_equivalent_total, 2),
        "upcoming_30d_total": round(upcoming_30d_total, 2),
        "price_hikes_count": sum(1 for s in subscriptions if s["price_hike_detected"]),
    }
