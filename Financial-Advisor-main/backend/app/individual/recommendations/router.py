"""
Personalized Age-Based Financial Plan & Recommendations Router.
"""
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.individual.recommendations.planner import generate_personalized_plan

router = APIRouter(prefix="/plan", tags=["Individual - Personalized Plan"])


class UpdatePlanPreferencesRequest(BaseModel):
    age: int = Field(..., ge=18, le=90)
    retirement_age: int = Field(60, ge=40, le=80)
    risk_preference: str = Field("MODERATE", pattern="^(CONSERVATIVE|MODERATE|AGGRESSIVE)$")


@router.get("/personalized")
async def get_personalized_plan(
    age: Optional[int] = Query(None, ge=18, le=90),
    retirement_age: Optional[int] = Query(None, ge=40, le=80),
    risk_preference: Optional[str] = Query(None, pattern="^(CONSERVATIVE|MODERATE|AGGRESSIVE)$"),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """
    Compute a personalized financial plan based on the user's age,
    time horizon, and decaying risk appetite, combined with live data.
    """
    return await generate_personalized_plan(
        user_id=current_user["_id"],
        db=db,
        age_override=age,
        retirement_age_override=retirement_age,
        risk_preference_override=risk_preference,
    )


@router.put("/preferences")
async def update_plan_preferences(
    body: UpdatePlanPreferencesRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Persist user's age, retirement age, and risk preference, then return updated plan."""
    now = datetime.utcnow()
    approx_dob = now.replace(year=max(1930, now.year - body.age), month=1, day=1)

    await db.profiles.update_one(
        {"user_id": current_user["_id"]},
        {
            "$set": {
                "date_of_birth": approx_dob,
                "risk_profile": body.risk_preference,
                "updated_at": now,
            }
        },
        upsert=True,
    )

    await db.retirement_plans.update_one(
        {"user_id": current_user["_id"]},
        {
            "$set": {
                "current_age": body.age,
                "retirement_age": body.retirement_age,
                "updated_at": now,
            }
        },
        upsert=True,
    )

    return await generate_personalized_plan(
        user_id=current_user["_id"],
        db=db,
        age_override=body.age,
        retirement_age_override=body.retirement_age,
        risk_preference_override=body.risk_preference,
    )
