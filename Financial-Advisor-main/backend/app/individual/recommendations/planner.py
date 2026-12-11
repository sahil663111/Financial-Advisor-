"""
Age-Based Dynamic Risk & Glide-Path Planning Algorithm.

Models how an individual's risk appetite and optimal asset allocation
naturally decrease with age and proximity to retirement, then personalizes
monthly surplus deployment, rebalancing deltas, and actionable suggestions
from the user's real financial data.
"""
from datetime import datetime
from typing import Any, Optional

_EQUITY_TYPES = {"STOCKS", "MUTUAL_FUNDS", "ETF"}
_DEBT_TYPES = {"BONDS", "FD"}
_GOLD_TYPES = {"GOLD"}

_RISK_MODIFIER = {
    "CONSERVATIVE": -10.0,
    "MODERATE": 0.0,
    "AGGRESSIVE": 10.0,
}


def compute_age_from_dob(dob: Optional[datetime], now: Optional[datetime] = None) -> Optional[int]:
    """Compute whole years of age from date_of_birth."""
    if not dob:
        return None
    ref = now or datetime.utcnow()
    years = ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))
    return max(18, min(90, years))


def get_life_stage(age: int, retirement_age: int = 60) -> dict[str, str]:
    """Return life-stage metadata and planning focus for a given age."""
    if age < 30:
        return {
            "key": "EARLY_CAREER",
            "label": "Early Career (Wealth Accumulation)",
            "focus": "Maximize compounding with growth equity while building a 3–6 month emergency buffer.",
        }
    if age < 40:
        return {
            "key": "GROWTH",
            "label": "Career Growth (Compound & Goal Building)",
            "focus": "Balance high-growth equity SIPs with major life goals (home, family) and term/health cover.",
        }
    if age < max(45, retirement_age - 10):
        return {
            "key": "PEAK_EARNING",
            "label": "Peak Earning (Balanced Acceleration)",
            "focus": "Lock in steady fixed-income allocation alongside core equity as retirement horizon narrows.",
        }
    if age < retirement_age:
        return {
            "key": "PRE_RETIREMENT",
            "label": "Pre-Retirement (De-Risking & Capital Lock-in)",
            "focus": "Gradually shift equity gains into debt/bonds to protect against sequence-of-returns crashes.",
        }
    return {
        "key": "RETIREMENT",
        "label": "Retirement (Capital Preservation & Income)",
        "focus": "Prioritize capital safety, inflation-adjusted withdrawal income, and low-volatility instruments.",
    }


def compute_age_risk_allocation(
    age: int,
    retirement_age: int = 60,
    risk_preference: str = "MODERATE",
) -> dict[str, Any]:
    """
    Core 3-phase glide-path algorithm where risk appetite decays smoothly with age:
      1. Accumulation phase (age <= retirement_age - 10): 85% -> 60% base equity
      2. Pre-retirement de-risking phase (last 10 yrs):   60% -> 35% base equity
      3. Post-retirement preservation (>= retirement_age): 35% -> 15% base equity

    Adjusted by user's risk preference (CONSERVATIVE -10%, MODERATE 0%, AGGRESSIVE +10%).
    """
    clamped_age = max(18, min(90, int(age)))
    ret_age = max(clamped_age + 1 if clamped_age < 40 else 45, min(80, int(retirement_age)))
    years_to_retire = max(0, ret_age - clamped_age)
    pref = (risk_preference or "MODERATE").upper()
    if pref not in _RISK_MODIFIER:
        pref = "MODERATE"

    derisk_start = max(25, ret_age - 10)

    if clamped_age <= 22:
        base_equity = 85.0
    elif clamped_age < derisk_start:
        span = max(1, derisk_start - 22)
        base_equity = 85.0 - ((clamped_age - 22) / span) * 25.0
    elif clamped_age < ret_age:
        span = max(1, ret_age - derisk_start)
        base_equity = 60.0 - ((clamped_age - derisk_start) / span) * 25.0
    else:
        base_equity = max(15.0, 35.0 - (clamped_age - ret_age) * 1.0)

    equity_pct = round(max(10.0, min(90.0, base_equity + _RISK_MODIFIER[pref])), 1)
    gold_pct = 10.0 if clamped_age < 50 else 12.0
    if equity_pct + gold_pct > 95.0:
        gold_pct = round(max(5.0, 95.0 - equity_pct), 1)
    debt_pct = round(max(0.0, 100.0 - equity_pct - gold_pct), 1)

    # Sub-split within equity: younger users tilt more toward Mid/Small-Cap growth;
    # older users tilt heavily toward Core Large-Cap / Index / Dividend stability.
    if clamped_age <= 30:
        growth_share = 0.40
    elif clamped_age >= 55:
        growth_share = 0.15
    else:
        growth_share = 0.40 - ((clamped_age - 30) / 25.0) * 0.25

    core_equity_pct = round(equity_pct * (1.0 - growth_share), 1)
    growth_equity_pct = round(equity_pct - core_equity_pct, 1)

    # Effective risk appetite score (0-100) decaying with age
    risk_score = int(round(max(10, min(95, equity_pct * 1.05))))
    if risk_score >= 75:
        risk_category = "AGGRESSIVE_GROWTH"
        risk_label = "Aggressive Growth"
    elif risk_score >= 60:
        risk_category = "GROWTH"
        risk_label = "Growth"
    elif risk_score >= 45:
        risk_category = "BALANCED"
        risk_label = "Balanced"
    elif risk_score >= 30:
        risk_category = "CONSERVATIVE_INCOME"
        risk_label = "Conservative Income"
    else:
        risk_category = "CAPITAL_PRESERVATION"
        risk_label = "Capital Preservation"

    # Blended expected return (% p.a.): Equity 12.5%, Debt 7.0%, Gold 8.0%
    expected_return_pct = round(
        (equity_pct * 12.5 + debt_pct * 7.0 + gold_pct * 8.0) / 100.0, 2
    )

    stage = get_life_stage(clamped_age, ret_age)

    return {
        "age": clamped_age,
        "retirement_age": ret_age,
        "years_to_retire": years_to_retire,
        "risk_preference": pref,
        "risk_appetite_score": risk_score,
        "risk_category": risk_category,
        "risk_label": risk_label,
        "life_stage": stage,
        "expected_return_pct": expected_return_pct,
        "target_allocation": {
            "equity_pct": equity_pct,
            "core_equity_pct": core_equity_pct,
            "growth_equity_pct": growth_equity_pct,
            "debt_pct": debt_pct,
            "gold_pct": gold_pct,
        },
    }


def build_glide_path_curve(
    retirement_age: int = 60,
    risk_preference: str = "MODERATE",
) -> list[dict[str, Any]]:
    """Generate target allocation and risk score curve from age 20 to 80."""
    points = []
    for a in range(20, 81, 5):
        alloc = compute_age_risk_allocation(a, retirement_age, risk_preference)
        points.append({
            "age": a,
            "equity_pct": alloc["target_allocation"]["equity_pct"],
            "debt_pct": alloc["target_allocation"]["debt_pct"],
            "gold_pct": alloc["target_allocation"]["gold_pct"],
            "risk_score": alloc["risk_appetite_score"],
            "expected_return_pct": alloc["expected_return_pct"],
            "stage": alloc["life_stage"]["label"],
        })
    return points


async def generate_personalized_plan(
    user_id: str,
    db,
    age_override: Optional[int] = None,
    retirement_age_override: Optional[int] = None,
    risk_preference_override: Optional[str] = None,
) -> dict[str, Any]:
    """
    Generate a complete age-based personalized financial plan combining
    the glide-path algorithm with the user's live MongoDB financial data.
    """
    now = datetime.utcnow()
    this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    profile = await db.profiles.find_one({"user_id": user_id}) or {}
    ret_plan = await db.retirement_plans.find_one({"user_id": user_id}) or {}
    credit = await db.credit_profiles.find_one({"user_id": user_id}) or {}

    # Resolve user's age & preferences
    dob_age = compute_age_from_dob(profile.get("date_of_birth"), now)
    saved_age = ret_plan.get("current_age") or dob_age or 30
    effective_age = age_override if age_override is not None else saved_age
    effective_ret_age = (
        retirement_age_override
        if retirement_age_override is not None
        else ret_plan.get("retirement_age", 60)
    )
    effective_pref = (
        risk_preference_override
        or profile.get("risk_profile")
        or "MODERATE"
    ).upper()

    # Core age-based calculation
    core = compute_age_risk_allocation(effective_age, effective_ret_age, effective_pref)
    target = core["target_allocation"]

    # Fetch live income & expenses (this month, fallback to latest month if current is empty)
    inc_cur = [doc async for doc in db.income.aggregate([
        {"$match": {"user_id": user_id, "date": {"$gte": this_month_start}}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}},
    ])]
    monthly_income = float(inc_cur[0]["total"]) if inc_cur else float(ret_plan.get("current_monthly_income", 0) or 0)

    exp_cur = [doc async for doc in db.expenses.aggregate([
        {"$match": {"user_id": user_id, "date": {"$gte": this_month_start}}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}},
    ])]
    monthly_expenses = float(exp_cur[0]["total"]) if exp_cur else float(ret_plan.get("current_monthly_expenses", 0) or 0)
    monthly_surplus = max(0.0, monthly_income - monthly_expenses)

    # Fetch live portfolio & categorize into Equity / Debt / Gold / Other
    bucket_values = {"equity": 0.0, "debt": 0.0, "gold": 0.0, "other": 0.0}
    total_portfolio = 0.0
    async for inv in db.investments.find({"user_id": user_id}):
        val = float(inv["quantity"]) * float(inv["current_price"])
        total_portfolio += val
        atype = str(inv.get("asset_type", "OTHER")).upper()
        if atype in _EQUITY_TYPES:
            bucket_values["equity"] += val
        elif atype in _DEBT_TYPES:
            bucket_values["debt"] += val
        elif atype in _GOLD_TYPES:
            bucket_values["gold"] += val
        else:
            bucket_values["other"] += val

    if total_portfolio > 0:
        actual_alloc = {
            "equity_pct": round(bucket_values["equity"] / total_portfolio * 100, 1),
            "debt_pct": round(bucket_values["debt"] / total_portfolio * 100, 1),
            "gold_pct": round(bucket_values["gold"] / total_portfolio * 100, 1),
            "other_pct": round(bucket_values["other"] / total_portfolio * 100, 1),
        }
    else:
        actual_alloc = {"equity_pct": 0.0, "debt_pct": 0.0, "gold_pct": 0.0, "other_pct": 0.0}

    rebalance = [
        {
            "bucket": "Equity (Stocks, Mutual Funds, ETFs)",
            "key": "equity",
            "actual_pct": actual_alloc["equity_pct"],
            "target_pct": target["equity_pct"],
            "diff_pct": round(actual_alloc["equity_pct"] - target["equity_pct"], 1),
            "actual_inr": round(bucket_values["equity"], 2),
            "target_inr": round(total_portfolio * target["equity_pct"] / 100, 2),
        },
        {
            "bucket": "Fixed Income & Debt (FD, Bonds, PPF)",
            "key": "debt",
            "actual_pct": actual_alloc["debt_pct"],
            "target_pct": target["debt_pct"],
            "diff_pct": round(actual_alloc["debt_pct"] - target["debt_pct"], 1),
            "actual_inr": round(bucket_values["debt"], 2),
            "target_inr": round(total_portfolio * target["debt_pct"] / 100, 2),
        },
        {
            "bucket": "Gold / Inflation Hedge (SGB, Gold ETF)",
            "key": "gold",
            "actual_pct": actual_alloc["gold_pct"],
            "target_pct": target["gold_pct"],
            "diff_pct": round(actual_alloc["gold_pct"] - target["gold_pct"], 1),
            "actual_inr": round(bucket_values["gold"], 2),
            "target_inr": round(total_portfolio * target["gold_pct"] / 100, 2),
        },
    ]

    # Check Emergency Fund & Debt-to-Income guardrails
    emergency_goal = await db.financial_goals.find_one({
        "user_id": user_id, "goal_type": "EMERGENCY_FUND", "is_active": True
    })
    required_emergency = max(100000.0, monthly_expenses * 6) if monthly_expenses > 0 else 300000.0
    current_emergency = float(emergency_goal.get("current_amount", 0)) if emergency_goal else 0.0
    emergency_ratio = current_emergency / max(1.0, required_emergency)

    monthly_emi = float(credit.get("monthly_emi", 0) or 0)
    dti_pct = round((monthly_emi / monthly_income * 100), 1) if monthly_income > 0 else 0.0

    # Monthly Surplus Allocation Plan (₹/month)
    emergency_reserve_pct = 25.0 if emergency_ratio < 0.75 else 0.0
    investable_surplus = monthly_surplus * (1.0 - emergency_reserve_pct / 100.0)
    monthly_plan = {
        "monthly_surplus": round(monthly_surplus, 2),
        "emergency_fund_monthly": round(monthly_surplus * (emergency_reserve_pct / 100.0), 2),
        "core_equity_sip": round(investable_surplus * (target["core_equity_pct"] / 100.0), 2),
        "growth_equity_sip": round(investable_surplus * (target["growth_equity_pct"] / 100.0), 2),
        "debt_fixed_monthly": round(investable_surplus * (target["debt_pct"] / 100.0), 2),
        "gold_monthly": round(investable_surplus * (target["gold_pct"] / 100.0), 2),
    }

    # Build Personalized Suggestions
    suggestions: list[dict[str, str]] = []

    # 1. Age-stage & risk glide-path guidance
    if core["age"] < 30:
        suggestions.append({
            "priority": "HIGH",
            "category": "ALLOCATION",
            "title": f"Maximize Equity Compounding at Age {core['age']}",
            "description": (
                f"With {core['years_to_retire']} years to retirement, your risk capacity is high "
                f"(score {core['risk_appetite_score']}/100). Target {target['equity_pct']}% in equities "
                f"({target['core_equity_pct']}% Nifty 50/Large-Cap + {target['growth_equity_pct']}% Mid/Flexi-Cap) "
                f"for an expected blended return of ~{core['expected_return_pct']}% p.a."
            ),
            "action_text": "Automate monthly equity SIPs",
        })
    elif core["age"] < 45:
        suggestions.append({
            "priority": "MEDIUM",
            "category": "ALLOCATION",
            "title": f"Growth + Stability Mix for Age {core['age']}",
            "description": (
                f"At age {core['age']}, your optimal risk score is {core['risk_appetite_score']}/100. "
                f"Keep {target['equity_pct']}% in equity for growth while anchoring {target['debt_pct']}% "
                f"in PPF/EPF/Bonds/FD and {target['gold_pct']}% in Sovereign Gold Bonds."
            ),
            "action_text": "Maintain disciplined SIP step-up (10%/yr)",
        })
    elif core["age"] < core["retirement_age"]:
        suggestions.append({
            "priority": "HIGH",
            "category": "RETIREMENT",
            "title": f"Pre-Retirement De-Risking at Age {core['age']}",
            "description": (
                f"You are {core['years_to_retire']} years away from retirement. Risk appetite naturally tapers "
                f"to {core['risk_appetite_score']}/100 — shift incremental savings toward {target['debt_pct']}% "
                f"fixed income (Debt Funds/G-Secs/FD) so a market downturn cannot derail your corpus."
            ),
            "action_text": "Start annual equity-to-debt glide shift",
        })
    else:
        suggestions.append({
            "priority": "HIGH",
            "category": "RETIREMENT",
            "title": f"Capital Preservation & SWP Strategy (Age {core['age']})",
            "description": (
                f"In retirement, limit equity volatility to {target['equity_pct']}% (large-cap/dividend) and hold "
                f"{target['debt_pct']}% in senior-citizen/safe fixed income + {target['gold_pct']}% gold to generate steady monthly income."
            ),
            "action_text": "Set up SWP & 2-year cash bucket",
        })

    # 2. Portfolio Rebalancing Alert (comparing actual vs age target)
    if total_portfolio > 0:
        eq_diff = actual_alloc["equity_pct"] - target["equity_pct"]
        if eq_diff > 10:
            suggestions.append({
                "priority": "HIGH",
                "category": "REBALANCING",
                "title": f"Overweight Equity by {eq_diff:.1f}% for Your Age",
                "description": (
                    f"Your portfolio holds {actual_alloc['equity_pct']}% in equities vs your age-{core['age']} "
                    f"target of {target['equity_pct']}%. Consider routing new contributions into Bonds/FD/PPF "
                    f"or trimming high-beta stocks to protect capital."
                ),
                "action_text": "Rebalance toward Fixed Income",
            })
        elif eq_diff < -10:
            suggestions.append({
                "priority": "MEDIUM",
                "category": "REBALANCING",
                "title": f"Underweight Equity by {abs(eq_diff):.1f}% for Your Age",
                "description": (
                    f"Your portfolio has {actual_alloc['equity_pct']}% equity vs the {target['equity_pct']}% target "
                    f"for age {core['age']}. You may be leaving long-term inflation-beating growth on the table."
                ),
                "action_text": "Increase monthly equity SIP allocation",
            })

    # 3. Emergency Fund Safety Guardrail
    if emergency_ratio < 0.75:
        suggestions.append({
            "priority": "HIGH",
            "category": "EMERGENCY_FUND",
            "title": "Build 6-Month Emergency Buffer First",
            "description": (
                f"Your emergency reserve covers {round(emergency_ratio * 100)}% of your 6-month target "
                f"(₹{current_emergency:,.0f} / ₹{required_emergency:,.0f}). Direct ₹{monthly_plan['emergency_fund_monthly']:,.0f}/mo "
                f"into a liquid fund or sweep-in FD before taking extra equity risk."
            ),
            "action_text": "Top up Emergency Fund goal",
        })

    # 4. Debt / DTI Guardrail
    if dti_pct > 35:
        suggestions.append({
            "priority": "HIGH",
            "category": "DEBT",
            "title": f"High Debt-to-Income Ratio ({dti_pct}%)",
            "description": (
                f"Your EMIs consume {dti_pct}% of monthly income. Reducing high-interest loans below 30% DTI "
                f"frees up cash flow and safely increases your effective risk capacity."
            ),
            "action_text": "Prioritize prepaying highest-interest loan",
        })

    # 5. Protection & Tax suggestion based on age
    if core["age"] < 55:
        suggestions.append({
            "priority": "MEDIUM",
            "category": "INSURANCE",
            "title": "Review Term Life & Health Cover",
            "description": (
                f"At age {core['age']}, lock in pure term insurance (10–15x annual income) and ₹10L+ health cover "
                f"while premiums are still affordable, and claim Sec 80C / 80D tax deductions."
            ),
            "action_text": "Check Tax Planner deductions",
        })

    return {
        **core,
        "saved_age": saved_age,
        "saved_risk_preference": (profile.get("risk_profile") or "MODERATE").upper(),
        "financial_snapshot": {
            "monthly_income": round(monthly_income, 2),
            "monthly_expenses": round(monthly_expenses, 2),
            "monthly_surplus": round(monthly_surplus, 2),
            "total_portfolio_value": round(total_portfolio, 2),
            "monthly_emi": round(monthly_emi, 2),
            "dti_pct": dti_pct,
            "emergency_fund_current": round(current_emergency, 2),
            "emergency_fund_target": round(required_emergency, 2),
            "emergency_fund_pct": round(min(100.0, emergency_ratio * 100), 1),
        },
        "actual_allocation": actual_alloc,
        "rebalancing": rebalance,
        "monthly_surplus_plan": monthly_plan,
        "glide_path_curve": build_glide_path_curve(effective_ret_age, effective_pref),
        "suggestions": suggestions,
        "disclaimer": (
            "Age-based glide-path allocations are algorithmic educational guidelines, "
            "not SEBI-registered investment advice."
        ),
    }
