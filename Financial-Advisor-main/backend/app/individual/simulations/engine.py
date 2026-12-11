"""
Stochastic Monte Carlo FIRE & Life-Event Stress-Test Simulation Engine.

Models sequence-of-returns risk, age-based glide-path volatility decay,
Lean/Regular/Fat/Coast FIRE milestones, and Black-Swan / life-event shocks
across hundreds of randomized market paths.
"""
import math
import random
from typing import Any

from app.individual.recommendations.planner import compute_age_risk_allocation

# Capital market assumptions for Indian asset classes (annual nominal return & volatility)
EQUITY_MEAN = 0.125
EQUITY_STD = 0.175
DEBT_MEAN = 0.072
DEBT_STD = 0.042
GOLD_MEAN = 0.085
GOLD_STD = 0.115


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


def compute_fire_milestones(
    current_age: int,
    target_fire_age: int,
    monthly_expenses: float,
    current_investments: float,
    monthly_sip: float,
    inflation_rate_pct: float = 6.0,
    expected_return_pct: float = 11.5,
    safe_withdrawal_rate_pct: float = 3.5,
) -> dict[str, Any]:
    """Compute Indian inflation-adjusted Lean, Regular, Fat, and Coast FIRE targets."""
    annual_exp = max(12000.0, monthly_expenses * 12.0)
    swr = max(2.5, min(6.0, safe_withdrawal_rate_pct)) / 100.0
    multiplier = 1.0 / swr  # 3.5% SWR -> ~28.57x annual expenses

    lean_fire = round(annual_exp * 0.70 * multiplier, 0)
    regular_fire = round(annual_exp * multiplier, 0)
    fat_fire = round(annual_exp * 1.45 * multiplier, 0)

    years_to_target = max(1, target_fire_age - current_age)
    r_real = max(0.01, ((1 + expected_return_pct / 100.0) / (1 + inflation_rate_pct / 100.0)) - 1.0)
    # Coast FIRE today = Regular FIRE / (1 + r_real)^years
    coast_fire = round(regular_fire / ((1 + r_real) ** years_to_target), 0)

    # Estimate projected deterministic FIRE age (in real rupees)
    running = current_investments
    projected_fire_age: int | None = None
    for yr in range(0, 60):
        if running >= regular_fire:
            projected_fire_age = current_age + yr
            break
        running = running * (1 + r_real) + (monthly_sip * 12.0)

    progress_pct = round(min(100.0, (current_investments / max(regular_fire, 1.0)) * 100.0), 1)
    coast_achieved = current_investments >= coast_fire

    return {
        "safe_withdrawal_rate_pct": round(swr * 100.0, 2),
        "corpus_multiplier": round(multiplier, 1),
        "annual_expenses": round(annual_exp, 0),
        "lean_fire_target": lean_fire,
        "regular_fire_target": regular_fire,
        "fat_fire_target": fat_fire,
        "coast_fire_target": coast_fire,
        "coast_fire_achieved": coast_achieved,
        "current_fire_progress_pct": progress_pct,
        "projected_fire_age": projected_fire_age,
    }


def run_monte_carlo_simulation(
    current_age: int,
    retirement_age: int = 55,
    life_expectancy: int = 85,
    current_corpus: float = 1_500_000.0,
    monthly_income: float = 120_000.0,
    monthly_expenses: float = 55_000.0,
    monthly_sip: float = 45_000.0,
    annual_sip_stepup_pct: float = 8.0,
    inflation_rate_pct: float = 6.0,
    risk_preference: str = "MODERATE",
    use_age_glide_path: bool = True,
    custom_equity_pct: float = 65.0,
    num_simulations: int = 600,
    shocks: list[dict[str, Any]] | None = None,
    seed: int | None = 42,
) -> dict[str, Any]:
    """
    Simulate `num_simulations` stochastic wealth paths from `current_age` to `life_expectancy`.

    Each shock item in `shocks` may specify:
      - year_offset (int >= 0): years from now when the shock strikes
      - type: "MARKET_CRASH" | "JOB_LOSS" | "LUMP_EXPENSE" | "WINDFALL"
      - magnitude_pct (for MARKET_CRASH, e.g. 35 -> -35% equity shock)
      - amount (for LUMP_EXPENSE / WINDFALL)
      - duration_months (for JOB_LOSS, e.g. 6 -> 6 months without income/SIP)
      - label (str)
    """
    current_age = max(18, min(75, int(current_age)))
    retirement_age = max(current_age + 1, min(80, int(retirement_age)))
    life_expectancy = max(retirement_age + 5, min(100, int(life_expectancy)))
    total_years = life_expectancy - current_age
    num_simulations = max(100, min(2000, int(num_simulations)))
    shocks = shocks or []

    rng = random.Random(seed)
    inf = inflation_rate_pct / 100.0
    stepup = annual_sip_stepup_pct / 100.0

    # Pre-index shocks by year_offset
    shocks_by_year: dict[int, list[dict[str, Any]]] = {}
    for sh in shocks:
        yr = max(0, min(total_years, int(sh.get("year_offset", 0))))
        shocks_by_year.setdefault(yr, []).append(sh)

    # Pre-compute annual return & volatility schedule using Age-Based Glide Path
    year_params: list[tuple[float, float, float]] = []  # (mean, std, equity_weight)
    for yr in range(total_years + 1):
        age_at_yr = current_age + yr
        if use_age_glide_path:
            alloc = compute_age_risk_allocation(age_at_yr, retirement_age, risk_preference)
            eq_w = alloc["target_allocation"]["equity_pct"] / 100.0
            debt_w = alloc["target_allocation"]["debt_pct"] / 100.0
            gold_w = alloc["target_allocation"]["gold_pct"] / 100.0
        else:
            eq_w = max(0.0, min(1.0, custom_equity_pct / 100.0))
            gold_w = 0.08 if eq_w <= 0.92 else 0.0
            debt_w = max(0.0, 1.0 - eq_w - gold_w)

        port_mean = eq_w * EQUITY_MEAN + debt_w * DEBT_MEAN + gold_w * GOLD_MEAN
        # Approximate portfolio volatility accounting for partial diversification (corr ~ 0.25)
        var = (
            (eq_w * EQUITY_STD) ** 2
            + (debt_w * DEBT_STD) ** 2
            + (gold_w * GOLD_STD) ** 2
            + 2 * 0.25 * (eq_w * EQUITY_STD) * (gold_w * GOLD_STD)
        )
        port_std = math.sqrt(max(1e-6, var))
        year_params.append((port_mean, port_std, round(eq_w * 100.0, 1)))

    # Run Monte Carlo trajectories (stored in today's real purchasing power for intuitive comparison!)
    all_paths: list[list[float]] = [[] for _ in range(total_years + 1)]
    survived_count = 0
    ruin_ages: list[int] = []
    corpus_at_retirement: list[float] = []
    retire_yr_idx = retirement_age - current_age

    for _ in range(num_simulations):
        corpus = float(current_corpus)
        annual_sip = float(monthly_sip) * 12.0
        annual_exp = float(monthly_expenses) * 12.0
        ruined_age: int | None = None

        for yr in range(total_years + 1):
            # Convert nominal to real (today's purchasing power)
            deflator = (1.0 + inf) ** yr
            real_corpus = corpus / deflator
            all_paths[yr].append(round(max(0.0, real_corpus), 0))

            if yr == retire_yr_idx:
                corpus_at_retirement.append(max(0.0, real_corpus))

            if yr == total_years:
                break

            mean_r, std_r, eq_pct = year_params[yr]
            # Log-normal return draw to preserve positivity of (1 + r)
            sampled_r = rng.gauss(mean_r, std_r)
            sampled_r = max(-0.55, min(0.65, sampled_r))

            # Cashflow for year yr (nominal)
            cashflow = annual_sip if (current_age + yr) < retirement_age else -annual_exp

            # Apply any scheduled shock in year yr
            for sh in shocks_by_year.get(yr, []):
                stype = (sh.get("type") or "").upper()
                if stype == "MARKET_CRASH":
                    crash_pct = max(5.0, min(70.0, float(sh.get("magnitude_pct", 35.0)))) / 100.0
                    # Equity portion drops sharply; debt shields the rest
                    sampled_r = -(crash_pct * (eq_pct / 100.0)) + ((1 - eq_pct / 100.0) * 0.05)
                elif stype == "JOB_LOSS":
                    months_lost = max(1, min(24, int(sh.get("duration_months", 6))))
                    if (current_age + yr) < retirement_age:
                        # Lose SIP during job loss + pay expenses out of corpus
                        frac = months_lost / 12.0
                        cashflow = annual_sip * (1.0 - frac) - (annual_exp * frac)
                elif stype == "LUMP_EXPENSE":
                    amt_nom = float(sh.get("amount", 1_000_000.0)) * deflator
                    cashflow -= amt_nom
                elif stype == "WINDFALL":
                    amt_nom = float(sh.get("amount", 1_000_000.0)) * deflator
                    cashflow += amt_nom

            corpus = corpus * (1.0 + sampled_r) + cashflow
            if corpus <= 0.0:
                corpus = 0.0
                if ruined_age is None:
                    ruined_age = current_age + yr + 1

            annual_sip *= (1.0 + stepup)
            annual_exp *= (1.0 + inf)

        if ruined_age is None:
            survived_count += 1
        else:
            ruin_ages.append(ruined_age)

    # Aggregate percentile cone
    fan_chart = []
    for yr in range(total_years + 1):
        vals = sorted(all_paths[yr])
        fan_chart.append({
            "age": current_age + yr,
            "year_offset": yr,
            "equity_pct": year_params[yr][2],
            "p10": round(_percentile(vals, 10), 0),
            "p25": round(_percentile(vals, 25), 0),
            "p50": round(_percentile(vals, 50), 0),
            "p75": round(_percentile(vals, 75), 0),
            "p90": round(_percentile(vals, 90), 0),
        })

    terminal_sorted = sorted(all_paths[total_years])
    retire_sorted = sorted(corpus_at_retirement)
    success_prob = round((survived_count / num_simulations) * 100.0, 1)

    fire_metrics = compute_fire_milestones(
        current_age=current_age,
        target_fire_age=retirement_age,
        monthly_expenses=monthly_expenses,
        current_investments=current_corpus,
        monthly_sip=monthly_sip,
        inflation_rate_pct=inflation_rate_pct,
        expected_return_pct=year_params[0][0] * 100.0,
    )

    # Human Life Value & Shock Buffer Check
    annual_income = monthly_income * 12.0
    recommended_term_cover = round(annual_income * max(10, min(20, retirement_age - current_age)), 0)
    emergency_months_funded = round(current_corpus / max(monthly_expenses, 1.0), 1)

    # Actionable verdict
    if success_prob >= 90:
        verdict = "RESILIENT — Your plan withstands 90%+ of randomized market & shock futures."
    elif success_prob >= 75:
        verdict = "MODERATELY ROBUST — Strong base case, though severe early drawdowns create tail risk."
    else:
        verdict = "FRAGILE UNDER STRESS — Increasing SIP step-up, delaying retirement 2-3 years, or trimming burn boosts survival sharply."

    return {
        "simulations_run": num_simulations,
        "real_terms": True,
        "success_probability_pct": success_prob,
        "survived_paths": survived_count,
        "depleted_paths": num_simulations - survived_count,
        "median_ruin_age": int(_percentile(sorted(ruin_ages), 50)) if ruin_ages else None,
        "corpus_at_retirement_real": {
            "p10": round(_percentile(retire_sorted, 10), 0),
            "p50": round(_percentile(retire_sorted, 50), 0),
            "p90": round(_percentile(retire_sorted, 90), 0),
        },
        "terminal_corpus_real": {
            "p10": round(_percentile(terminal_sorted, 10), 0),
            "p50": round(_percentile(terminal_sorted, 50), 0),
            "p90": round(_percentile(terminal_sorted, 90), 0),
        },
        "fan_chart": fan_chart,
        "fire_milestones": fire_metrics,
        "protection_audit": {
            "recommended_term_cover": recommended_term_cover,
            "recommended_health_cover": 1_500_000 if annual_income >= 1_200_000 else 1_000_000,
            "wealth_to_monthly_burn_months": emergency_months_funded,
        },
        "shocks_applied": shocks,
        "verdict": verdict,
    }
