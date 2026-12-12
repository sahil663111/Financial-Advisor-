from datetime import datetime
from typing import List, Dict, Any
from bson import ObjectId

def _period_start(now: datetime, period: str) -> datetime:
    p = (period or "MONTHLY").upper()
    if p == "YEARLY":
        return now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    if p == "QUARTERLY":
        q_month = ((now.month - 1) // 3) * 3 + 1
        return now.replace(month=q_month, day=1, hour=0, minute=0, second=0, microsecond=0)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def get_budgets_with_spend(org_id: str, db) -> List[Dict[str, Any]]:
    """
    Fetches all budgets for an organization and calculates current period spend
    from approved business expenses (`biz_expenses`) and payroll runs (`payroll_runs`).
    """
    now = datetime.utcnow()

    cursor = db.biz_budgets.find({"org_id": org_id})
    budgets = []

    async for budget in cursor:
        cat = str(budget.get("category", "")).upper()
        period = str(budget.get("period", "MONTHLY")).upper()
        start_of_period = _period_start(now, period)

        pipeline = [
            {
                "$match": {
                    "org_id": org_id,
                    "category": cat,
                    "$or": [
                        {"approval_status": "APPROVED"},
                        {"approval_status": {"$exists": False}, "status": "APPROVED"},
                    ],
                    "date": {"$gte": start_of_period},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "total": {"$sum": "$amount"},
                }
            },
        ]

        spend_cursor = db.biz_expenses.aggregate(pipeline)
        spend_results = [doc async for doc in spend_cursor]
        current_spend = float(spend_results[0]["total"]) if spend_results else 0.0

        # Include approved/paid payroll runs matching the target period
        if cat == "PAYROLL":
            q_month = ((now.month - 1) // 3) * 3 + 1
            if period == "MONTHLY":
                pr_query = {"org_id": org_id, "status": {"$in": ["APPROVED", "PAID"]}, "period_year": now.year, "period_month": now.month}
            elif period == "QUARTERLY":
                pr_query = {"org_id": org_id, "status": {"$in": ["APPROVED", "PAID"]}, "period_year": now.year, "period_month": {"$gte": q_month, "$lte": now.month}}
            else:
                pr_query = {"org_id": org_id, "status": {"$in": ["APPROVED", "PAID"]}, "period_year": now.year}
            async for pr in db.payroll_runs.find(pr_query):
                totals = pr.get("totals") or {}
                current_spend += float(totals.get("employer_cost") or totals.get("gross") or 0.0)

        current_spend = round(current_spend, 2)
        budget_amount = float(budget.get("amount", 1.0) or 1.0)
        utilization = round((current_spend / budget_amount) * 100.0, 2) if budget_amount > 0 else 0.0

        if utilization >= 100:
            await trigger_budget_alert(org_id, cat, "EXCEEDED", db)
        elif utilization >= 80:
            await trigger_budget_alert(org_id, cat, "WARNING", db)

        budgets.append({
            "id": str(budget["_id"]),
            "category": cat,
            "amount": budget_amount,
            "period": period,
            "current_spend": current_spend,
            "utilization_pct": min(utilization, 1000.0),
            "created_at": budget.get("created_at") or now,
            "updated_at": budget.get("updated_at") or now,
        })

    return budgets

async def trigger_budget_alert(org_id: str, category: str, alert_type: str, db):
    """
    Creates a notification if a budget limit is reached, avoiding duplicate spam.
    """
    now = datetime.utcnow()
    # Check if we already alerted for this category today
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    
    msg = f"Budget {alert_type}: Your {category} budget has {'exceeded 100%' if alert_type == 'EXCEEDED' else 'reached 80%'} of its limit."
    
    existing = await db.notifications.find_one({
        "org_id": org_id,
        "message": msg,
        "created_at": {"$gte": start_of_day}
    })
    
    if not existing:
        await db.notifications.insert_one({
            "org_id": org_id,
            "title": f"Budget Alert: {category}",
            "message": msg,
            "type": "BUDGET_ALERT",
            "is_read": False,
            "created_at": now
        })
