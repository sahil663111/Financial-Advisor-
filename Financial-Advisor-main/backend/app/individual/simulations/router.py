"""Individual Monte Carlo FIRE & Life-Event Stress-Test Simulation Router."""
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.individual.ai.tools.financial_tools import get_financial_summary
from app.individual.recommendations.planner import compute_age_from_dob
from app.individual.simulations.engine import run_monte_carlo_simulation
from app.utils.exceptions import bad_request, not_found

router = APIRouter(prefix="/simulations", tags=["Individual - Monte Carlo & FIRE Lab"])


class ShockInput(BaseModel):
    year_offset: int = Field(0, ge=0, le=60)
    type: Literal["MARKET_CRASH", "JOB_LOSS", "LUMP_EXPENSE", "WINDFALL"]
    magnitude_pct: float = Field(35.0, ge=5.0, le=75.0)
    duration_months: int = Field(6, ge=1, le=24)
    amount: float = Field(1_000_000.0, ge=0.0)
    label: str = ""


class MonteCarloRequest(BaseModel):
    current_age: int = Field(32, ge=18, le=75)
    retirement_age: int = Field(55, ge=25, le=80)
    life_expectancy: int = Field(85, ge=55, le=100)
    current_corpus: float = Field(1_500_000.0, ge=0.0)
    monthly_income: float = Field(120_000.0, ge=0.0)
    monthly_expenses: float = Field(55_000.0, ge=1000.0)
    monthly_sip: float = Field(45_000.0, ge=0.0)
    annual_sip_stepup_pct: float = Field(8.0, ge=0.0, le=35.0)
    inflation_rate_pct: float = Field(6.0, ge=1.0, le=15.0)
    risk_preference: Literal["CONSERVATIVE", "MODERATE", "AGGRESSIVE"] = "MODERATE"
    use_age_glide_path: bool = True
    custom_equity_pct: float = Field(65.0, ge=0.0, le=100.0)
    num_simulations: int = Field(600, ge=100, le=2000)
    shocks: list[ShockInput] = Field(default_factory=list)


class SaveScenarioRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    params: MonteCarloRequest


async def _build_user_baseline(user_id: str, db) -> dict[str, Any]:
    summary = await get_financial_summary(user_id)
    profile = await db.profiles.find_one({"user_id": user_id}) or {}
    ret_plan = await db.retirement_plans.find_one({"user_id": user_id}) or {}
    legacy_profile = await db.financial_profiles.find_one({"user_id": user_id}) or {}

    # Combine investment portfolio + liquid net worth assets if available
    liquid_assets = 0.0
    async for item in db.net_worth_items.find({"user_id": user_id, "item_type": "ASSET"}):
        if item.get("is_liquid", True):
            liquid_assets += float(item.get("amount", 0.0))

    monthly_inc = float(
        summary.get("monthly_income_inr")
        or ret_plan.get("current_monthly_income")
        or legacy_profile.get("monthly_income")
        or 120_000.0
    )
    monthly_exp = float(
        summary.get("monthly_expenses_inr")
        or ret_plan.get("current_monthly_expenses")
        or legacy_profile.get("monthly_expenses")
        or 55_000.0
    )
    if monthly_exp < 5_000:
        monthly_exp = max(25_000.0, monthly_inc * 0.45)

    portfolio_val = float(summary.get("portfolio_value_inr") or 0.0)
    current_corpus = round(portfolio_val + liquid_assets, 0)
    if current_corpus <= 0:
        current_corpus = 1_200_000.0

    monthly_sip = round(max(10_000.0, max(0.0, monthly_inc - monthly_exp) * 0.75), 0)

    dob_age = compute_age_from_dob(profile.get("date_of_birth"))
    age = int(ret_plan.get("current_age") or dob_age or legacy_profile.get("age") or 32)
    retirement_age = int(ret_plan.get("retirement_age") or legacy_profile.get("retirement_age") or max(age + 15, 55))
    if retirement_age <= age:
        retirement_age = min(80, age + 10)
    risk_pref = str(profile.get("risk_profile") or legacy_profile.get("risk_preference") or "MODERATE").upper()
    if risk_pref not in ("CONSERVATIVE", "MODERATE", "AGGRESSIVE"):
        risk_pref = "MODERATE"

    return {
        "current_age": age,
        "retirement_age": min(retirement_age, 65),
        "life_expectancy": 85,
        "current_corpus": current_corpus,
        "monthly_income": round(monthly_inc, 0),
        "monthly_expenses": round(monthly_exp, 0),
        "monthly_sip": monthly_sip,
        "annual_sip_stepup_pct": 8.0,
        "inflation_rate_pct": 6.0,
        "risk_preference": risk_pref,
        "use_age_glide_path": True,
        "custom_equity_pct": 65.0,
        "num_simulations": 600,
    }


@router.get("/baseline")
async def get_simulation_baseline(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Hydrate Monte Carlo FIRE & Stress Lab from user's real MongoDB financials + saved scenarios."""
    user_id = current_user["_id"]
    baseline_params = await _build_user_baseline(user_id, db)
    sim = run_monte_carlo_simulation(**baseline_params)

    scenarios = []
    async for doc in db.simulation_scenarios.find({"user_id": user_id}).sort("created_at", -1).limit(20):
        scenarios.append({
            "id": str(doc["_id"]),
            "name": doc["name"],
            "created_at": doc["created_at"].isoformat(),
            "params": doc["params"],
            "summary": doc["summary"],
        })

    return {
        "baseline_params": baseline_params,
        "simulation": sim,
        "saved_scenarios": scenarios,
    }


@router.post("/run")
async def run_simulation(
    body: MonteCarloRequest,
    current_user: dict = Depends(get_current_user),
):
    """Execute custom Monte Carlo & Life-Event Stress simulation."""
    shocks = [s.model_dump() for s in body.shocks]
    return run_monte_carlo_simulation(
        current_age=body.current_age,
        retirement_age=body.retirement_age,
        life_expectancy=body.life_expectancy,
        current_corpus=body.current_corpus,
        monthly_income=body.monthly_income,
        monthly_expenses=body.monthly_expenses,
        monthly_sip=body.monthly_sip,
        annual_sip_stepup_pct=body.annual_sip_stepup_pct,
        inflation_rate_pct=body.inflation_rate_pct,
        risk_preference=body.risk_preference,
        use_age_glide_path=body.use_age_glide_path,
        custom_equity_pct=body.custom_equity_pct,
        num_simulations=body.num_simulations,
        shocks=shocks,
    )


@router.post("/scenarios")
async def save_scenario(
    body: SaveScenarioRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Run and persist a named Monte Carlo stress scenario for comparison."""
    user_id = current_user["_id"]
    shocks = [s.model_dump() for s in body.params.shocks]
    sim = run_monte_carlo_simulation(
        current_age=body.params.current_age,
        retirement_age=body.params.retirement_age,
        life_expectancy=body.params.life_expectancy,
        current_corpus=body.params.current_corpus,
        monthly_income=body.params.monthly_income,
        monthly_expenses=body.params.monthly_expenses,
        monthly_sip=body.params.monthly_sip,
        annual_sip_stepup_pct=body.params.annual_sip_stepup_pct,
        inflation_rate_pct=body.params.inflation_rate_pct,
        risk_preference=body.params.risk_preference,
        use_age_glide_path=body.params.use_age_glide_path,
        custom_equity_pct=body.params.custom_equity_pct,
        num_simulations=body.params.num_simulations,
        shocks=shocks,
    )

    now = datetime.now(timezone.utc)
    doc = {
        "user_id": user_id,
        "name": body.name.strip(),
        "params": body.params.model_dump(),
        "summary": {
            "success_probability_pct": sim["success_probability_pct"],
            "p10_retirement": sim["corpus_at_retirement_real"]["p10"],
            "p50_retirement": sim["corpus_at_retirement_real"]["p50"],
            "p90_retirement": sim["corpus_at_retirement_real"]["p90"],
            "regular_fire_target": sim["fire_milestones"]["regular_fire_target"],
            "projected_fire_age": sim["fire_milestones"]["projected_fire_age"],
            "shocks_count": len(shocks),
        },
        "created_at": now,
    }
    res = await db.simulation_scenarios.insert_one(doc)
    return {
        "id": str(res.inserted_id),
        "name": doc["name"],
        "created_at": now.isoformat(),
        "params": doc["params"],
        "summary": doc["summary"],
        "simulation": sim,
    }


@router.delete("/scenarios/{scenario_id}")
async def delete_scenario(
    scenario_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Delete a saved stress scenario."""
    try:
        oid = ObjectId(scenario_id)
    except Exception:
        raise bad_request("Invalid scenario id")

    res = await db.simulation_scenarios.delete_one({"_id": oid, "user_id": current_user["_id"]})
    if res.deleted_count == 0:
        raise not_found("Scenario not found")
    return {"deleted": True, "id": scenario_id}
