"""
Business Stress Testing & Cash-Flow Early Warning Service.
Combines rolling-backtested forecast baseline, ML invoice payment-delay predictions,
scheduled payroll, and vendor bills to estimate shortage probability and warning lead time.
"""
from datetime import datetime
from typing import Any

from app.business.finance.cashflow_service import get_cash_metrics
from app.business.ml.forecasting_service import generate_cashflow_forecast
from app.business.ml.invoice_delay_service import predict_open_invoices
from app.business.ml.schemas import StressTestRequest


async def run_business_stress_test(org_id: str, req: StressTestRequest, db) -> dict[str, Any]:
    metrics = await get_cash_metrics(org_id, db)
    forecast = await generate_cashflow_forecast(org_id, db, months_back=12, forecast_months=req.horizon_months)
    invoice_delays = await predict_open_invoices(org_id, db)

    starting_cash = float(metrics.get("cash_balance", 0.0) or 0.0)
    monthly_history = metrics.get("monthly_trend", [])

    # Estimate baseline monthly inflows/outflows
    future_rev = [p.forecast_value for p in forecast.revenue_forecast if p.forecast_value is not None]
    future_exp = [p.forecast_value for p in forecast.expense_forecast if p.forecast_value is not None]

    if not future_rev and monthly_history:
        avg_in = sum(m.get("cash_in", 0.0) for m in monthly_history[-3:]) / max(1, len(monthly_history[-3:]))
        avg_out = sum(m.get("cash_out", 0.0) for m in monthly_history[-3:]) / max(1, len(monthly_history[-3:]))
        future_rev = [avg_in] * req.horizon_months
        future_exp = [avg_out] * req.horizon_months
    elif not future_rev:
        future_rev = [0.0] * req.horizon_months
        future_exp = [0.0] * req.horizon_months

    # Upcoming payroll commitment (latest active payroll run or active employees)
    latest_payroll = await db.payroll_runs.find_one({"org_id": org_id}, sort=[("period_year", -1), ("period_month", -1)])
    monthly_payroll = float((latest_payroll or {}).get("totals", {}).get("employer_cost", 0.0) or 0.0)

    # Pending vendor bills
    pending_bills_total = 0.0
    async for bill in db.biz_bills.find({"org_id": org_id, "status": {"$in": ["PENDING", "PARTIALLY_PAID", "OVERDUE"]}}):
        pending_bills_total += float(bill.get("amount_due", bill.get("total_amount", 0.0)) or 0.0)

    open_receivables = float(invoice_delays.get("total_open_receivables", 0.0) or 0.0)
    high_risk_receivables = float(invoice_delays.get("high_risk_receivables", 0.0) or 0.0)
    ml_avg_delay = float(invoice_delays.get("weighted_avg_predicted_delay_days", 0.0) or 0.0)

    # Shocked monthly simulation
    rev_factor = max(0.0, 1.0 + (req.revenue_shock_pct / 100.0))
    exp_factor = max(0.0, 1.0 + (req.expense_shock_pct / 100.0))
    total_delay_days = ml_avg_delay + req.invoice_delay_shock_days
    collection_deferral_ratio = min(0.65, max(0.0, total_delay_days / 60.0))

    baseline_cash = starting_cash
    stressed_cash = starting_cash
    timeline = []
    first_shortage_month = None
    min_stressed_cash = starting_cash

    for m_idx in range(req.horizon_months):
        base_in = float(future_rev[m_idx]) if m_idx < len(future_rev) else float(future_rev[-1])
        base_out = float(future_exp[m_idx]) if m_idx < len(future_exp) else float(future_exp[-1])

        # Month 1 absorbs deferral of high-risk receivables & pending bills pressure
        deferred_inflow = (open_receivables * collection_deferral_ratio) if m_idx == 0 else 0.0
        recovered_inflow = (open_receivables * collection_deferral_ratio * 0.6) if m_idx == 1 else 0.0
        bill_pressure = (pending_bills_total * 0.5) if m_idx == 0 else (pending_bills_total * 0.25 if m_idx == 1 else 0.0)

        stressed_in = max(0.0, base_in * rev_factor - deferred_inflow + recovered_inflow)
        stressed_out = (base_out * exp_factor) + req.extra_monthly_payroll + (bill_pressure * 0.15)

        baseline_cash = round(baseline_cash + (base_in - base_out), 2)
        stressed_cash = round(stressed_cash + (stressed_in - stressed_out), 2)
        min_stressed_cash = min(min_stressed_cash, stressed_cash)

        if stressed_cash < 0 and first_shortage_month is None:
            first_shortage_month = m_idx + 1

        timeline.append({
            "month_index": m_idx + 1,
            "baseline_inflow": round(base_in, 2),
            "baseline_outflow": round(base_out, 2),
            "baseline_ending_cash": baseline_cash,
            "stressed_inflow": round(stressed_in, 2),
            "stressed_outflow": round(stressed_out, 2),
            "stressed_ending_cash": stressed_cash,
        })

    # Early-warning drivers & counterfactual mitigation
    drivers = []
    if high_risk_receivables > 0:
        drivers.append(f"₹{high_risk_receivables:,.0f} in high-risk receivables predicted to pay late (ML avg delay: {ml_avg_delay} days)")
    if req.revenue_shock_pct < 0:
        drivers.append(f"Revenue shock of {req.revenue_shock_pct:.0f}% applied across {req.horizon_months} months")
    if req.extra_monthly_payroll > 0:
        drivers.append(f"Added fixed payroll shock of ₹{req.extra_monthly_payroll:,.0f}/month")
    if pending_bills_total > 0:
        drivers.append(f"₹{pending_bills_total:,.0f} in pending vendor bills due")

    mitigations = []
    if first_shortage_month is not None:
        deficit = abs(min_stressed_cash)
        mitigations.append({
            "action": "Accelerate collection of high-risk overdue invoices",
            "estimated_cash_impact": round(min(high_risk_receivables or open_receivables, deficit), 2),
        })
        mitigations.append({
            "action": "Defer non-essential operating spend by 15%",
            "estimated_cash_impact": round(sum(t["stressed_outflow"] for t in timeline) * 0.15, 2),
        })

    return {
        "starting_cash": round(starting_cash, 2),
        "min_stressed_cash": round(min_stressed_cash, 2),
        "shortage_detected": first_shortage_month is not None,
        "warning_lead_time_months": first_shortage_month,
        "monthly_payroll_baseline": round(monthly_payroll, 2),
        "open_receivables": round(open_receivables, 2),
        "high_risk_receivables": round(high_risk_receivables, 2),
        "pending_bills": round(pending_bills_total, 2),
        "timeline": timeline,
        "drivers": drivers,
        "mitigations": mitigations,
        "forecast_model_metadata": forecast.model_metadata,
        "invoice_delay_model_source": invoice_delays["model_info"]["training_source"],
    }
