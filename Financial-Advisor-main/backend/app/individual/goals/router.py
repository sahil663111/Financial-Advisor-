import math
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends
from bson import ObjectId
from pydantic import BaseModel, Field
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.utils.exceptions import not_found, bad_request
from app.ml.goal_model.simulator import (
    ESSENTIAL_DEFAULT_CATEGORIES,
    simulate_goal_bootstrap,
    compute_reverse_goal_plan,
)

router = APIRouter(prefix="/goals", tags=["Individual - Goals"])


class ReversePlanRequest(BaseModel):
    locked_categories: list[str] = Field(default_factory=lambda: sorted(ESSENTIAL_DEFAULT_CATEGORIES))
    target_success_prob_pct: float = Field(default=80.0, ge=50.0, le=95.0)
    max_category_cut_pct: float = Field(default=45.0, ge=5.0, le=85.0)
    extra_income_monthly: float = Field(default=0.0, ge=0.0)


async def _load_user_cashflow_history(user_id: str, db, months_back: int = 6):
    start = datetime.utcnow() - timedelta(days=months_back * 31)
    incomes = [doc async for doc in db.income.find({"user_id": user_id, "date": {"$gte": start}})]
    expenses = [doc async for doc in db.expenses.find({"user_id": user_id, "date": {"$gte": start}})]

    inc_by_month: dict[str, float] = {}
    exp_by_month: dict[str, float] = {}
    cat_totals: dict[str, float] = {}

    for doc in incomes:
        dt = doc.get("date")
        if isinstance(dt, datetime):
            key = dt.strftime("%Y-%m")
            inc_by_month[key] = inc_by_month.get(key, 0.0) + float(doc.get("amount", 0.0) or 0.0)

    for doc in expenses:
        dt = doc.get("date")
        amt = float(doc.get("amount", 0.0) or 0.0)
        cat = (doc.get("category") or "OTHER").upper()
        if isinstance(dt, datetime):
            key = dt.strftime("%Y-%m")
            exp_by_month[key] = exp_by_month.get(key, 0.0) + amt
        cat_totals[cat] = cat_totals.get(cat, 0.0) + amt

    all_months = sorted(set(list(inc_by_month.keys()) + list(exp_by_month.keys())))
    inc_series = [inc_by_month.get(m, 0.0) for m in all_months]
    exp_series = [exp_by_month.get(m, 0.0) for m in all_months]

    denom_months = max(1, len(all_months))
    cat_monthly_avg = {cat: round(total / denom_months, 2) for cat, total in cat_totals.items()}
    counts = {"income_records": len(incomes), "expense_records": len(expenses)}
    return inc_series, exp_series, cat_monthly_avg, counts


class GoalRequest(BaseModel):
    name: str
    goal_type: str = "OTHER"
    target_amount: float
    current_amount: float = 0.0
    target_date: datetime
    inflation_rate: float = 6.0
    expected_return: float = 12.0
    monthly_contribution: float = 0.0


def calculate_goal_projection(
    target_amount: float,
    current_amount: float,
    target_date: datetime,
    inflation_rate: float,
    expected_return: float,
    monthly_contribution: float,
) -> dict:
    months_remaining = max(1, int((target_date - datetime.utcnow()).days / 30))
    monthly_rate = expected_return / 100 / 12
    monthly_inflation = inflation_rate / 100 / 12

    # Inflation-adjusted target
    inflation_adjusted_target = target_amount * ((1 + monthly_inflation) ** months_remaining)

    # Future value of current savings
    fv_current = current_amount * ((1 + monthly_rate) ** months_remaining)

    # Future value of monthly contributions
    if monthly_rate > 0:
        fv_contributions = monthly_contribution * (((1 + monthly_rate) ** months_remaining - 1) / monthly_rate)
    else:
        fv_contributions = monthly_contribution * months_remaining

    projected_total = fv_current + fv_contributions
    shortfall = max(0, inflation_adjusted_target - projected_total)
    progress_pct = min(100, (current_amount / target_amount) * 100) if target_amount > 0 else 0

    # Required monthly contribution to meet the inflation-adjusted target
    if monthly_rate > 0 and months_remaining > 0:
        remaining_needed = max(0, inflation_adjusted_target - fv_current)
        req_monthly = remaining_needed * monthly_rate / (((1 + monthly_rate) ** months_remaining) - 1)
    else:
        req_monthly = max(0, inflation_adjusted_target - current_amount) / max(1, months_remaining)

    return {
        "months_remaining": months_remaining,
        "inflation_adjusted_target": round(inflation_adjusted_target, 2),
        "projected_amount": round(projected_total, 2),
        "shortfall": round(shortfall, 2),
        "progress_pct": round(progress_pct, 1),
        "required_monthly_contribution": round(req_monthly, 2),
        "on_track": shortfall == 0,
    }


@router.get("/")
async def list_goals(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    cursor = db.financial_goals.find({"user_id": current_user["_id"], "is_active": True})
    goals = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        # Attach projection
        proj = calculate_goal_projection(
            doc["target_amount"], doc["current_amount"], doc["target_date"],
            doc.get("inflation_rate", 6.0), doc.get("expected_return", 12.0),
            doc.get("monthly_contribution", 0),
        )
        doc["projection"] = proj
        goals.append(doc)
    return goals


@router.post("/")
async def create_goal(
    request: GoalRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    doc = {
        "user_id": current_user["_id"],
        "name": request.name,
        "goal_type": request.goal_type.upper(),
        "target_amount": request.target_amount,
        "current_amount": request.current_amount,
        "target_date": request.target_date,
        "inflation_rate": request.inflation_rate,
        "expected_return": request.expected_return,
        "monthly_contribution": request.monthly_contribution,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    result = await db.financial_goals.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    doc["projection"] = calculate_goal_projection(
        request.target_amount, request.current_amount, request.target_date,
        request.inflation_rate, request.expected_return, request.monthly_contribution,
    )
    return doc


@router.put("/{goal_id}")
async def update_goal(
    goal_id: str,
    request: GoalRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = await db.financial_goals.find_one(
        {"_id": ObjectId(goal_id), "user_id": current_user["_id"]}
    )
    if not existing:
        raise not_found("Goal")

    updates = request.model_dump()
    updates["goal_type"] = updates["goal_type"].upper()
    updates["updated_at"] = datetime.utcnow()
    await db.financial_goals.update_one({"_id": ObjectId(goal_id)}, {"$set": updates})
    updated = await db.financial_goals.find_one({"_id": ObjectId(goal_id)})
    updated["_id"] = str(updated["_id"])
    return updated


@router.delete("/{goal_id}")
async def delete_goal(
    goal_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    result = await db.financial_goals.update_one(
        {"_id": ObjectId(goal_id), "user_id": current_user["_id"]},
        {"$set": {"is_active": False}},
    )
    if result.matched_count == 0:
        raise not_found("Goal")
    return {"message": "Goal deleted"}


@router.get("/{goal_id}/projection")
async def get_goal_projection(
    goal_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    if not ObjectId.is_valid(goal_id):
        raise bad_request("Invalid goal ID")
    goal = await db.financial_goals.find_one(
        {"_id": ObjectId(goal_id), "user_id": current_user["_id"]}
    )
    if not goal:
        raise not_found("Goal")
    return calculate_goal_projection(
        goal["target_amount"], goal["current_amount"], goal["target_date"],
        goal.get("inflation_rate", 6.0), goal.get("expected_return", 12.0),
        goal.get("monthly_contribution", 0),
    )


@router.get("/{goal_id}/simulate")
async def simulate_goal_bootstrap_endpoint(
    goal_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Run 2,000-path paired block bootstrap simulation for this goal."""
    if not ObjectId.is_valid(goal_id):
        raise bad_request("Invalid goal ID")
    goal = await db.financial_goals.find_one(
        {"_id": ObjectId(goal_id), "user_id": current_user["_id"]}
    )
    if not goal:
        raise not_found("Goal")

    inc_series, exp_series, _, counts = await _load_user_cashflow_history(current_user["_id"], db)
    months_rem = max(1, int((goal["target_date"] - datetime.utcnow()).days / 30))
    sim = simulate_goal_bootstrap(
        target_amount=goal["target_amount"],
        current_amount=goal.get("current_amount", 0.0),
        months_remaining=months_rem,
        inflation_rate=goal.get("inflation_rate", 6.0),
        expected_return=goal.get("expected_return", 12.0),
        monthly_contribution=goal.get("monthly_contribution", 0.0),
        monthly_income_series=inc_series,
        monthly_expense_series=exp_series,
    )
    sim["evidence"] = {
        **counts,
        "history_months": len(inc_series),
        "simulation_method": "paired_block_bootstrap_2000_paths",
    }
    return sim


@router.post("/{goal_id}/reverse-plan")
async def reverse_plan_goal(
    goal_id: str,
    req: ReversePlanRequest = ReversePlanRequest(),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Find minimal feasible budget changes or timeline extension to achieve this goal."""
    if not ObjectId.is_valid(goal_id):
        raise bad_request("Invalid goal ID")
    goal = await db.financial_goals.find_one(
        {"_id": ObjectId(goal_id), "user_id": current_user["_id"]}
    )
    if not goal:
        raise not_found("Goal")

    inc_series, exp_series, cat_avg, counts = await _load_user_cashflow_history(current_user["_id"], db)
    return compute_reverse_goal_plan(
        goal=goal,
        monthly_income_series=inc_series,
        monthly_expense_series=exp_series,
        category_monthly_avg=cat_avg,
        locked_categories=req.locked_categories,
        target_success_prob_pct=req.target_success_prob_pct,
        max_category_cut_pct=req.max_category_cut_pct,
        extra_income_monthly=req.extra_income_monthly,
        evidence_counts=counts,
    )
