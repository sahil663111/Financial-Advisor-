"""Individual Unified Net Worth & Debt Payoff Simulator router."""
from datetime import datetime
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.utils.exceptions import not_found

router = APIRouter(prefix="/net-worth", tags=["Individual - Net Worth & Debt"])


class NetWorthItemRequest(BaseModel):
    item_type: str = Field(..., pattern="^(ASSET|LIABILITY)$")
    category: str  # BANK_CASH, EPF_PPF, REAL_ESTATE, VEHICLE, HOME_LOAN, CAR_LOAN, PERSONAL_LOAN, CREDIT_CARD, OTHER
    name: str
    amount: float = Field(..., ge=0)
    interest_rate: float = Field(0.0, ge=0, le=60)
    monthly_emi: float = Field(0.0, ge=0)
    is_liquid: bool = True
    notes: Optional[str] = None


class DebtSimulateRequest(BaseModel):
    extra_monthly_payment: float = Field(0.0, ge=0)


def _simulate_strategy(debts: list[dict], extra_monthly: float, strategy: str) -> dict:
    """
    Simulate debt payoff using either AVALANCHE (highest rate first)
    or SNOWBALL (lowest balance first).
    """
    active = [
        {
            "name": d["name"],
            "balance": float(d["amount"]),
            "rate": float(d.get("interest_rate", 10.0)) / 100.0 / 12.0,
            "min_emi": max(float(d.get("monthly_emi", 0.0)), float(d["amount"]) * 0.02),
        }
        for d in debts
        if float(d["amount"]) > 0
    ]
    if not active:
        return {"months": 0, "total_interest": 0.0, "order": []}

    if strategy == "AVALANCHE":
        active.sort(key=lambda x: (-x["rate"], x["balance"]))
    else:
        active.sort(key=lambda x: (x["balance"], -x["rate"]))

    order = [d["name"] for d in active]
    total_interest = 0.0
    months = 0
    max_months = 360

    while any(d["balance"] > 0.01 for d in active) and months < max_months:
        months += 1
        freed_extra = extra_monthly

        # Accrue monthly interest and pay minimum EMIs
        for d in active:
            if d["balance"] <= 0.01:
                freed_extra += d["min_emi"]
                continue
            interest = d["balance"] * d["rate"]
            total_interest += interest
            d["balance"] += interest
            pay = min(d["balance"], d["min_emi"])
            d["balance"] -= pay

        # Roll extra + freed EMIs into priority debt(s)
        rem_extra = freed_extra
        for d in active:
            if d["balance"] <= 0.01 or rem_extra <= 0:
                continue
            pay = min(d["balance"], rem_extra)
            d["balance"] -= pay
            rem_extra -= pay

    return {
        "months": months,
        "years": round(months / 12.0, 1),
        "total_interest": round(total_interest, 2),
        "order": order,
    }


@router.get("/")
async def get_net_worth_overview(
    extra_monthly: float = Query(0.0, ge=0),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    user_id = current_user["_id"]

    # 1. Auto-pull investments portfolio
    portfolio_total = 0.0
    liquid_portfolio = 0.0
    async for inv in db.investments.find({"user_id": user_id}):
        val = float(inv["quantity"]) * float(inv["current_price"])
        portfolio_total += val
        if str(inv.get("asset_type", "")).upper() in {"STOCKS", "MUTUAL_FUNDS", "ETF", "GOLD"}:
            liquid_portfolio += val

    # 2. Custom Net Worth items (Assets & Liabilities)
    assets = []
    liabilities = []
    custom_assets_total = 0.0
    custom_liquid = 0.0
    liabilities_total = 0.0

    async for doc in db.net_worth_items.find({"user_id": user_id}).sort("amount", -1):
        doc["_id"] = str(doc["_id"])
        amt = float(doc["amount"])
        if doc["item_type"] == "ASSET":
            assets.append(doc)
            custom_assets_total += amt
            if doc.get("is_liquid", True):
                custom_liquid += amt
        else:
            liabilities.append(doc)
            liabilities_total += amt

    # Breakdown by category
    asset_breakdown = []
    if portfolio_total > 0:
        asset_breakdown.append({
            "category": "INVESTMENT_PORTFOLIO",
            "label": "Investment Portfolio (Stocks, MF, FD, Gold)",
            "amount": round(portfolio_total, 2),
            "is_liquid": True,
        })
    for a in assets:
        asset_breakdown.append({
            "category": a["category"],
            "label": a["name"],
            "amount": round(float(a["amount"]), 2),
            "is_liquid": a.get("is_liquid", True),
        })

    total_assets = round(portfolio_total + custom_assets_total, 2)
    total_liabilities = round(liabilities_total, 2)
    net_worth = round(total_assets - total_liabilities, 2)
    liquid_assets = round(liquid_portfolio + custom_liquid, 2)

    # Debt payoff comparison
    baseline = _simulate_strategy(liabilities, 0.0, "AVALANCHE")
    avalanche = _simulate_strategy(liabilities, extra_monthly, "AVALANCHE")
    snowball = _simulate_strategy(liabilities, extra_monthly, "SNOWBALL")

    return {
        "summary": {
            "total_assets": total_assets,
            "portfolio_assets": round(portfolio_total, 2),
            "custom_assets": round(custom_assets_total, 2),
            "total_liabilities": total_liabilities,
            "net_worth": net_worth,
            "liquid_assets": liquid_assets,
            "illiquid_assets": round(max(0.0, total_assets - liquid_assets), 2),
            "debt_to_asset_pct": round((total_liabilities / total_assets) * 100, 1) if total_assets > 0 else 0.0,
            "total_monthly_emi": round(sum(float(l.get("monthly_emi", 0)) for l in liabilities), 2),
        },
        "assets": assets,
        "liabilities": liabilities,
        "asset_breakdown": asset_breakdown,
        "debt_payoff": {
            "extra_monthly_payment": extra_monthly,
            "baseline_months": baseline["months"],
            "baseline_interest": baseline["total_interest"],
            "avalanche": {
                **avalanche,
                "interest_saved": round(max(0.0, baseline["total_interest"] - avalanche["total_interest"]), 2),
                "months_saved": max(0, baseline["months"] - avalanche["months"]),
            },
            "snowball": {
                **snowball,
                "interest_saved": round(max(0.0, baseline["total_interest"] - snowball["total_interest"]), 2),
                "months_saved": max(0, baseline["months"] - snowball["months"]),
            },
        },
    }


@router.post("/items")
async def add_net_worth_item(
    req: NetWorthItemRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    doc = {
        "user_id": current_user["_id"],
        "item_type": req.item_type.upper(),
        "category": req.category.upper(),
        "name": req.name,
        "amount": req.amount,
        "interest_rate": req.interest_rate,
        "monthly_emi": req.monthly_emi,
        "is_liquid": req.is_liquid,
        "notes": req.notes,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.net_worth_items.insert_one(doc)
    doc["_id"] = str(res.inserted_id)
    return doc


@router.put("/items/{item_id}")
async def update_net_worth_item(
    item_id: str,
    req: NetWorthItemRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = await db.net_worth_items.find_one(
        {"_id": ObjectId(item_id), "user_id": current_user["_id"]}
    )
    if not existing:
        raise not_found("Net worth item")

    updates = req.model_dump()
    updates["item_type"] = updates["item_type"].upper()
    updates["category"] = updates["category"].upper()
    updates["updated_at"] = datetime.utcnow()
    await db.net_worth_items.update_one({"_id": ObjectId(item_id)}, {"$set": updates})
    updated = await db.net_worth_items.find_one({"_id": ObjectId(item_id)})
    updated["_id"] = str(updated["_id"])
    return updated


@router.delete("/items/{item_id}")
async def delete_net_worth_item(
    item_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    res = await db.net_worth_items.delete_one(
        {"_id": ObjectId(item_id), "user_id": current_user["_id"]}
    )
    if res.deleted_count == 0:
        raise not_found("Net worth item")
    return {"message": "Item deleted"}
