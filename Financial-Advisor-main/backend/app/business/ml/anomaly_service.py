from datetime import datetime
from typing import List
import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta
from bson import ObjectId

from app.business.ml.schemas import AnomalyResponse
from app.ml.expense_anomaly.detector import AnomalyDetector

detector = AnomalyDetector()


async def detect_expense_anomalies(org_id: str, db, days_back: int = 30) -> List[AnomalyResponse]:
    """
    Scans recent expenses against historical category baselines using
    Isolation Forest + robust MAD and records newly flagged anomalies.
    """
    now = datetime.utcnow()
    recent_start = now - relativedelta(days=days_back)
    history_start = now - relativedelta(days=180)  # Use 6 months for baseline

    # 1. Fetch recent expenses
    recent_expenses = [doc async for doc in db.biz_expenses.find({
        "org_id": org_id,
        "date": {"$gte": recent_start},
        "status": {"$ne": "REJECTED"},
    })]

    if not recent_expenses:
        return await fetch_unresolved_anomalies(org_id, db)

    # 2. Fetch historical amounts grouped by category for Isolation Forest + MAD
    hist_cursor = db.biz_expenses.find({
        "org_id": org_id,
        "date": {"$gte": history_start, "$lt": recent_start},
        "status": {"$ne": "REJECTED"},
    })
    hist_by_cat: dict[str, list[float]] = {}
    all_hist_amounts: list[float] = []
    async for doc in hist_cursor:
        amt = float(doc.get("amount", 0.0) or 0.0)
        if amt <= 0:
            continue
        cat = doc.get("category", "Uncategorized")
        hist_by_cat.setdefault(cat, []).append(amt)
        all_hist_amounts.append(amt)

    # 3. Detect using Isolation Forest + MAD
    new_anomalies = []
    for exp in recent_expenses:
        cat = exp.get("category", "Uncategorized")
        cat_amounts = hist_by_cat.get(cat, [])
        baseline_amounts = cat_amounts if len(cat_amounts) >= 3 else all_hist_amounts
        if len(baseline_amounts) < 3:
            continue

        arr = np.asarray(baseline_amounts, dtype=float)
        res = detector.detect(
            amount=float(exp["amount"]),
            category=cat,
            historical_avg=float(np.mean(arr)),
            historical_std=float(np.std(arr)),
            sample_count=len(baseline_amounts),
            historical_amounts=baseline_amounts,
        )

        if res.get("is_anomaly"):
            existing = await db.anomalies.find_one({"expense_id": str(exp["_id"])})
            if not existing:
                doc = {
                    "org_id": org_id,
                    "expense_id": str(exp["_id"]),
                    "date": exp.get("date"),
                    "amount": exp["amount"],
                    "category": cat,
                    "description": exp.get("description", "Unknown Expense"),
                    "z_score": res.get("z_score", 0.0),
                    "severity": res.get("severity") or "MEDIUM",
                    "reason": res.get("reason") or "Anomalous spend detected",
                    "is_resolved": False,
                    "detected_at": now,
                }
                new_anomalies.append(doc)
    
    if new_anomalies:
        await db.anomalies.insert_many(new_anomalies)

    return await fetch_unresolved_anomalies(org_id, db)

async def fetch_unresolved_anomalies(org_id: str, db) -> List[AnomalyResponse]:
    cursor = db.anomalies.find({"org_id": org_id, "is_resolved": False}).sort("detected_at", -1)
    results = []
    async for doc in cursor:
        results.append(AnomalyResponse(
            id=str(doc["_id"]),
            date=doc["date"],
            amount=doc["amount"],
            category=doc["category"],
            description=doc["description"],
            is_anomaly=True,
            z_score=doc["z_score"],
            severity=doc["severity"],
            reason=doc["reason"],
            is_resolved=doc["is_resolved"]
        ))
    return results

async def resolve_anomaly(org_id: str, anomaly_id: str, resolution_note: str, db):
    await db.anomalies.update_one(
        {"_id": ObjectId(anomaly_id), "org_id": org_id},
        {"$set": {
            "is_resolved": True,
            "resolution_note": resolution_note,
            "resolved_at": datetime.utcnow()
        }}
    )
