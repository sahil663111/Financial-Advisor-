"""Individual Budgets & Savings Pots router."""
from datetime import datetime
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.utils.exceptions import bad_request, not_found

router = APIRouter(prefix="/budgets", tags=["Individual - Budgets & Pots"])


class CategoryBudgetRequest(BaseModel):
    category: str
    monthly_limit: float = Field(..., gt=0)
    alert_threshold_pct: float = Field(80.0, ge=10, le=100)


class SavingsPotRequest(BaseModel):
    name: str
    target_amount: float = Field(..., gt=0)
    current_amount: float = Field(0.0, ge=0)
    icon: str = "🪙"
    color: str = "#6366f1"
    auto_rule: Optional[str] = None


class PotTransferRequest(BaseModel):
    amount: float = Field(..., gt=0)
    direction: str = Field("DEPOSIT", pattern="^(DEPOSIT|WITHDRAW)$")


@router.get("/")
async def get_budgets_and_pots(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Return monthly category budgets (with live spend) and savings pots."""
    user_id = current_user["_id"]
    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    days_in_month = 30
    days_remaining = max(1, days_in_month - now.day + 1)

    # Aggregate actual spend by category for the current month
    spent_pipeline = [
        {"$match": {"user_id": user_id, "date": {"$gte": month_start}}},
        {"$group": {"_id": "$category", "spent": {"$sum": "$amount"}, "tx_count": {"$sum": 1}}},
    ]
    spent_map: dict[str, dict] = {}
    async for doc in db.expenses.aggregate(spent_pipeline):
        spent_map[str(doc["_id"]).upper()] = {
            "spent": round(float(doc["spent"]), 2),
            "tx_count": int(doc["tx_count"]),
        }

    budgets = []
    total_budgeted = 0.0
    total_spent = 0.0

    async for doc in db.ind_budgets.find({"user_id": user_id}).sort("monthly_limit", -1):
        cat = str(doc["category"]).upper()
        limit_amt = float(doc["monthly_limit"])
        spent_info = spent_map.get(cat, {"spent": 0.0, "tx_count": 0})
        spent_amt = spent_info["spent"]
        remaining = round(limit_amt - spent_amt, 2)
        util_pct = round((spent_amt / limit_amt) * 100, 1) if limit_amt > 0 else 0.0
        threshold = float(doc.get("alert_threshold_pct", 80.0))

        if util_pct >= 100:
            status = "EXCEEDED"
        elif util_pct >= threshold:
            status = "WARNING"
        else:
            status = "ON_TRACK"

        daily_safe = round(max(0.0, remaining) / days_remaining, 2)
        total_budgeted += limit_amt
        total_spent += spent_amt

        budgets.append({
            "_id": str(doc["_id"]),
            "category": cat,
            "monthly_limit": limit_amt,
            "alert_threshold_pct": threshold,
            "spent": spent_amt,
            "tx_count": spent_info["tx_count"],
            "remaining": remaining,
            "utilization_pct": util_pct,
            "daily_safe_spend": daily_safe,
            "status": status,
        })

    pots = []
    total_pot_saved = 0.0
    total_pot_target = 0.0
    async for doc in db.savings_pots.find({"user_id": user_id}).sort("created_at", -1):
        cur = float(doc.get("current_amount", 0.0))
        tgt = float(doc.get("target_amount", 1.0))
        total_pot_saved += cur
        total_pot_target += tgt
        pots.append({
            "_id": str(doc["_id"]),
            "name": doc["name"],
            "target_amount": tgt,
            "current_amount": cur,
            "progress_pct": round(min(100.0, (cur / max(1.0, tgt)) * 100), 1),
            "icon": doc.get("icon", "🪙"),
            "color": doc.get("color", "#6366f1"),
            "auto_rule": doc.get("auto_rule"),
        })

    all_user_expenses = [
        doc async for doc in db.expenses.find({"user_id": user_id}).sort("date", 1).limit(1000)
    ]
    from app.ml.budget_forecaster import BudgetOverrunForecaster
    ml_fc = BudgetOverrunForecaster().forecast_all(budgets, all_user_expenses, reference_date=now)
    fc_by_cat = ml_fc.get("by_category", {})
    for b in budgets:
        b["ml_forecast"] = fc_by_cat.get(b["category"])

    return {
        "budgets": budgets,
        "summary": {
            "total_budgeted": round(total_budgeted, 2),
            "total_spent": round(total_spent, 2),
            "total_remaining": round(total_budgeted - total_spent, 2),
            "overall_utilization_pct": round((total_spent / total_budgeted) * 100, 1) if total_budgeted > 0 else 0.0,
            "days_remaining": days_remaining,
            "exceeded_count": sum(1 for b in budgets if b["status"] == "EXCEEDED"),
            "warning_count": sum(1 for b in budgets if b["status"] == "WARNING"),
            "predicted_overruns_count": ml_fc.get("high_risk_count", 0),
        },
        "ml_overrun_forecast": ml_fc,
        "pots": pots,
        "pots_summary": {
            "total_saved": round(total_pot_saved, 2),
            "total_target": round(total_pot_target, 2),
            "count": len(pots),
        },
    }


@router.get("/ml-forecast")
async def get_budget_ml_forecast(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Dedicated mid-month Ridge budget overrun and category spend forecast endpoint."""
    data = await get_budgets_and_pots(current_user=current_user, db=db)
    return data["ml_overrun_forecast"]


@router.post("/category")
async def upsert_category_budget(
    req: CategoryBudgetRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    cat = req.category.upper()
    await db.ind_budgets.update_one(
        {"user_id": current_user["_id"], "category": cat},
        {
            "$set": {
                "user_id": current_user["_id"],
                "category": cat,
                "monthly_limit": req.monthly_limit,
                "alert_threshold_pct": req.alert_threshold_pct,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    doc = await db.ind_budgets.find_one({"user_id": current_user["_id"], "category": cat})
    doc["_id"] = str(doc["_id"])
    return doc


@router.delete("/category/{budget_id}")
async def delete_category_budget(
    budget_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    res = await db.ind_budgets.delete_one({"_id": ObjectId(budget_id), "user_id": current_user["_id"]})
    if res.deleted_count == 0:
        raise not_found("Budget")
    return {"message": "Budget deleted"}


@router.post("/pots")
async def create_savings_pot(
    req: SavingsPotRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    doc = {
        "user_id": current_user["_id"],
        "name": req.name,
        "target_amount": req.target_amount,
        "current_amount": req.current_amount,
        "icon": req.icon,
        "color": req.color,
        "auto_rule": req.auto_rule,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.savings_pots.insert_one(doc)
    doc["_id"] = str(res.inserted_id)
    return doc


@router.post("/pots/{pot_id}/transfer")
async def transfer_pot_funds(
    pot_id: str,
    req: PotTransferRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    pot = await db.savings_pots.find_one({"_id": ObjectId(pot_id), "user_id": current_user["_id"]})
    if not pot:
        raise not_found("Savings Pot")

    cur = float(pot.get("current_amount", 0.0))
    if req.direction == "WITHDRAW":
        if req.amount > cur:
            raise bad_request("Cannot withdraw more than current pot balance")
        new_amt = round(cur - req.amount, 2)
    else:
        new_amt = round(cur + req.amount, 2)

    await db.savings_pots.update_one(
        {"_id": ObjectId(pot_id)},
        {"$set": {"current_amount": new_amt, "updated_at": datetime.utcnow()}},
    )
    updated = await db.savings_pots.find_one({"_id": ObjectId(pot_id)})
    updated["_id"] = str(updated["_id"])
    return updated


@router.delete("/pots/{pot_id}")
async def delete_savings_pot(
    pot_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    res = await db.savings_pots.delete_one({"_id": ObjectId(pot_id), "user_id": current_user["_id"]})
    if res.deleted_count == 0:
        raise not_found("Savings Pot")
    return {"message": "Savings pot deleted"}
