"""Individual Recurring Bills & Subscriptions Tracker router."""
from datetime import datetime, timedelta
from typing import Optional
from bson import ObjectId
from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.utils.exceptions import not_found

router = APIRouter(prefix="/subscriptions", tags=["Individual - Subscriptions & Bills"])


class SubscriptionRequest(BaseModel):
    name: str
    amount: float = Field(..., gt=0)
    category: str = "BILLS"
    billing_cycle: str = Field("MONTHLY", pattern="^(MONTHLY|QUARTERLY|YEARLY)$")
    next_due_date: datetime
    payment_method: str = "UPI"
    auto_pay: bool = True
    is_active: bool = True
    notes: Optional[str] = None


def _monthly_equivalent(amount: float, cycle: str) -> float:
    c = cycle.upper()
    if c == "QUARTERLY":
        return amount / 3.0
    if c == "YEARLY":
        return amount / 12.0
    return amount


def _advance_due_date(due: datetime, cycle: str) -> datetime:
    c = cycle.upper()
    if c == "QUARTERLY":
        return due + relativedelta(months=3)
    if c == "YEARLY":
        return due + relativedelta(years=1)
    return due + relativedelta(months=1)


@router.get("/")
async def list_subscriptions(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    seven_days = now + timedelta(days=7)

    items = []
    monthly_burn = 0.0
    upcoming_7_days = []

    cursor = db.ind_subscriptions.find({"user_id": current_user["_id"]}).sort("next_due_date", 1)
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        amt = float(doc["amount"])
        cycle = doc.get("billing_cycle", "MONTHLY").upper()
        active = bool(doc.get("is_active", True))
        due = doc["next_due_date"]
        days_until = (due.date() - now.date()).days if isinstance(due, datetime) else 0

        m_eq = _monthly_equivalent(amt, cycle) if active else 0.0
        monthly_burn += m_eq

        doc["monthly_equivalent"] = round(_monthly_equivalent(amt, cycle), 2)
        doc["days_until_due"] = days_until
        doc["is_overdue"] = active and days_until < 0
        doc["is_due_soon"] = active and 0 <= days_until <= 7

        if active and due <= seven_days:
            upcoming_7_days.append(doc)
        items.append(doc)

    return {
        "items": items,
        "summary": {
            "active_count": sum(1 for i in items if i.get("is_active", True)),
            "paused_count": sum(1 for i in items if not i.get("is_active", True)),
            "monthly_burn": round(monthly_burn, 2),
            "annual_cost": round(monthly_burn * 12, 2),
            "upcoming_7_days_count": len(upcoming_7_days),
            "upcoming_7_days_amount": round(sum(float(i["amount"]) for i in upcoming_7_days), 2),
        },
        "upcoming": upcoming_7_days,
    }


@router.post("/")
async def create_subscription(
    req: SubscriptionRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    doc = {
        "user_id": current_user["_id"],
        "name": req.name,
        "amount": req.amount,
        "category": req.category.upper(),
        "billing_cycle": req.billing_cycle.upper(),
        "next_due_date": req.next_due_date,
        "payment_method": req.payment_method.upper(),
        "auto_pay": req.auto_pay,
        "is_active": req.is_active,
        "notes": req.notes,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.ind_subscriptions.insert_one(doc)
    doc["_id"] = str(res.inserted_id)
    return doc


@router.put("/{sub_id}")
async def update_subscription(
    sub_id: str,
    req: SubscriptionRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = await db.ind_subscriptions.find_one(
        {"_id": ObjectId(sub_id), "user_id": current_user["_id"]}
    )
    if not existing:
        raise not_found("Subscription")

    updates = req.model_dump()
    updates["category"] = updates["category"].upper()
    updates["billing_cycle"] = updates["billing_cycle"].upper()
    updates["payment_method"] = updates["payment_method"].upper()
    updates["updated_at"] = datetime.utcnow()
    await db.ind_subscriptions.update_one({"_id": ObjectId(sub_id)}, {"$set": updates})
    updated = await db.ind_subscriptions.find_one({"_id": ObjectId(sub_id)})
    updated["_id"] = str(updated["_id"])
    return updated


@router.post("/{sub_id}/mark-paid")
async def mark_subscription_paid(
    sub_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Log an expense transaction for this subscription and advance next_due_date."""
    sub = await db.ind_subscriptions.find_one(
        {"_id": ObjectId(sub_id), "user_id": current_user["_id"]}
    )
    if not sub:
        raise not_found("Subscription")

    now = datetime.utcnow()
    await db.expenses.insert_one({
        "user_id": current_user["_id"],
        "amount": float(sub["amount"]),
        "category": sub.get("category", "BILLS"),
        "description": f"{sub['name']} ({sub.get('billing_cycle', 'MONTHLY').title()} bill)",
        "date": now,
        "payment_method": sub.get("payment_method", "UPI"),
        "merchant": sub["name"],
        "is_anomaly": False,
        "anomaly_reason": None,
        "ml_category_confidence": 1.0,
        "created_at": now,
        "updated_at": now,
    })

    next_due = _advance_due_date(sub["next_due_date"], sub.get("billing_cycle", "MONTHLY"))
    await db.ind_subscriptions.update_one(
        {"_id": ObjectId(sub_id)},
        {"$set": {"next_due_date": next_due, "last_paid_at": now, "updated_at": now}},
    )
    return {"message": "Payment logged to Expenses and next due date updated", "next_due_date": next_due}


@router.delete("/{sub_id}")
async def delete_subscription(
    sub_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    res = await db.ind_subscriptions.delete_one(
        {"_id": ObjectId(sub_id), "user_id": current_user["_id"]}
    )
    if res.deleted_count == 0:
        raise not_found("Subscription")
    return {"message": "Subscription deleted"}
