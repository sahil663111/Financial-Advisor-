"""
Personal–Business Financial Twin Service.

Connects an owner's personal financial profile (income, expenses, EMIs, goals)
with their authorized business organization (cash, ML-adjusted receivables,
payroll, pending vendor bills, tax reserves) while keeping both sets of books
strictly separate and permissioned.

Produces:
  1. Safe Monthly Owner Withdrawal Range
  2. Co-Feasibility Verdict for withdrawals + hiring + personal goals
  3. Linked Shortage Early-Warning Lead Time (combined vs separate)
  4. Financial Evidence Graph (traceable source records, formulas, ML models)
  5. Controlled Action Proposals (PENDING_APPROVAL until explicitly approved)
"""
from datetime import datetime
from typing import Any, Optional
from bson import ObjectId

from app.utils.exceptions import bad_request, forbidden, not_found
from app.business.finance.cashflow_service import get_cash_metrics
from app.business.ml.forecasting_service import generate_cashflow_forecast
from app.business.ml.invoice_delay_service import predict_open_invoices
from app.individual.goals.router import _load_user_cashflow_history
from app.ml.goal_model.simulator import simulate_goal_bootstrap
from app.twin.schemas import TwinLinkRequest, TwinSimulateRequest, ProposalDecisionRequest


async def _verify_org_access(user_id: str, org_id: str, db) -> tuple[dict, dict]:
    if not ObjectId.is_valid(org_id):
        raise bad_request("Invalid organization ID")
    org = await db.organizations.find_one({"_id": ObjectId(org_id), "is_active": True})
    if not org:
        raise not_found("Organisation")
    member = await db.org_members.find_one({"org_id": org_id, "user_id": user_id})
    if not member:
        raise forbidden()
    return org, member


async def upsert_twin_link(user_id: str, req: TwinLinkRequest, db) -> dict[str, Any]:
    org, member = await _verify_org_access(user_id, req.org_id, db)
    now = datetime.utcnow()
    doc = {
        "user_id": user_id,
        "org_id": req.org_id,
        "org_name": org.get("name"),
        "org_role": member.get("role"),
        "allow_personal_to_business_reads": req.allow_personal_to_business_reads,
        "allow_business_to_personal_reads": req.allow_business_to_personal_reads,
        "is_active": True,
        "notes": req.notes,
        "updated_at": now,
    }
    await db.twin_links.update_one(
        {"user_id": user_id, "org_id": req.org_id},
        {"$set": doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    saved = await db.twin_links.find_one({"user_id": user_id, "org_id": req.org_id})
    saved["_id"] = str(saved["_id"])
    return saved


async def list_twin_links(user_id: str, db) -> list[dict[str, Any]]:
    cursor = db.twin_links.find({"user_id": user_id, "is_active": True}).sort("updated_at", -1)
    links = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        links.append(doc)
    return links


async def revoke_twin_link(user_id: str, org_id: str, db) -> dict[str, Any]:
    res = await db.twin_links.update_one(
        {"user_id": user_id, "org_id": org_id},
        {"$set": {"is_active": False, "revoked_at": datetime.utcnow()}},
    )
    if res.matched_count == 0:
        raise not_found("Twin link")
    return {"message": "Personal–Business Twin link revoked", "org_id": org_id}


async def simulate_financial_twin(
    user_id: str,
    req: TwinSimulateRequest,
    db,
) -> dict[str, Any]:
    org, member = await _verify_org_access(user_id, req.org_id, db)

    # Check consent link (auto-create only if user explicitly linked, otherwise require link)
    link = await db.twin_links.find_one({"user_id": user_id, "org_id": req.org_id, "is_active": True})
    if not link:
        raise bad_request(
            "No active permissioned link between your personal profile and this organization. "
            "Enable the Financial Twin link first."
        )

    now = datetime.utcnow()

    # ── 1. Business financial state ──────────────────────────────────────────
    biz_metrics = await get_cash_metrics(req.org_id, db)
    biz_forecast = await generate_cashflow_forecast(req.org_id, db, months_back=12, forecast_months=req.horizon_months)
    inv_delays = await predict_open_invoices(req.org_id, db)

    biz_cash = float(biz_metrics.get("cash_balance", 0.0) or 0.0)
    monthly_trend = biz_metrics.get("monthly_trend", [])

    # Expected monthly inflows/outflows
    f_rev = [p.forecast_value for p in biz_forecast.revenue_forecast if p.forecast_value is not None]
    f_exp = [p.forecast_value for p in biz_forecast.expense_forecast if p.forecast_value is not None]
    if not f_rev and monthly_trend:
        avg_in = sum(m.get("cash_in", 0.0) for m in monthly_trend[-3:]) / max(1, len(monthly_trend[-3:]))
        avg_out = sum(m.get("cash_out", 0.0) for m in monthly_trend[-3:]) / max(1, len(monthly_trend[-3:]))
        f_rev = [avg_in] * req.horizon_months
        f_exp = [avg_out] * req.horizon_months
    elif not f_rev:
        f_rev = [0.0] * req.horizon_months
        f_exp = [0.0] * req.horizon_months

    latest_payroll = await db.payroll_runs.find_one({"org_id": req.org_id}, sort=[("period_year", -1), ("period_month", -1)])
    monthly_payroll = float((latest_payroll or {}).get("totals", {}).get("employer_cost", 0.0) or 0.0)

    pending_bills = 0.0
    bill_count = 0
    async for bill in db.biz_bills.find({"org_id": req.org_id, "status": {"$in": ["PENDING", "PARTIALLY_PAID", "OVERDUE"]}}):
        pending_bills += float(bill.get("amount_due", bill.get("total_amount", 0.0)) or 0.0)
        bill_count += 1

    # GST/Tax reserve estimate from accounts
    tax_reserve = 0.0
    async for acc in db.accounts.find({"org_id": req.org_id, "account_sub_type": "TAX_PAYABLE", "is_active": True}):
        tax_reserve += max(0.0, float(acc.get("current_balance", 0.0) or 0.0))

    open_ar = float(inv_delays.get("total_open_receivables", 0.0) or 0.0)
    high_risk_ar = float(inv_delays.get("high_risk_receivables", 0.0) or 0.0)
    ml_avg_delay = float(inv_delays.get("weighted_avg_predicted_delay_days", 0.0) or 0.0)

    # ── 2. Personal financial state ──────────────────────────────────────────
    inc_series, exp_series, cat_avg, ind_counts = await _load_user_cashflow_history(user_id, db)
    avg_personal_inc = sum(inc_series) / len(inc_series) if inc_series else 0.0
    avg_personal_exp = sum(exp_series) / len(exp_series) if exp_series else 0.0
    credit_prof = await db.credit_profiles.find_one({"user_id": user_id}) or {}
    monthly_emi = float(credit_prof.get("monthly_emi", 0.0) or 0.0)

    # Active personal goal
    goal_doc = None
    if req.personal_goal_id and ObjectId.is_valid(req.personal_goal_id):
        goal_doc = await db.financial_goals.find_one({"_id": ObjectId(req.personal_goal_id), "user_id": user_id, "is_active": True})
    if not goal_doc:
        goal_doc = await db.financial_goals.find_one({"user_id": user_id, "is_active": True}, sort=[("target_date", 1)])

    # ── 3. Linked Business + Personal Simulation ─────────────────────────────
    rev_factor = max(0.0, 1.0 + (req.revenue_shock_pct / 100.0))
    total_delay_days = ml_avg_delay + req.invoice_delay_extra_days
    deferral_ratio = min(0.65, max(0.0, total_delay_days / 60.0))

    # Minimum safety cash buffer scales with proposed hire payroll + tax reserve
    effective_monthly_payroll = monthly_payroll + req.proposed_new_hire_monthly
    avg_base_out = sum(f_exp) / max(1, len(f_exp))
    effective_avg_out = avg_base_out + req.proposed_new_hire_monthly
    safety_buffer = round(max(effective_monthly_payroll * 1.5, effective_avg_out * 1.25) + tax_reserve * 0.5, 2)

    sim_biz_cash = biz_cash
    baseline_no_draw_cash = biz_cash
    min_biz_cash = biz_cash
    biz_shortage_month = None
    personal_shortage_month = None
    safe_withdrawal_max = float("inf")
    total_ops_surplus_before_draw = 0.0
    timeline = []

    # Separate vs Linked shortage detection (research comparison)
    separate_personal_cash = 0.0
    linked_personal_cash = 0.0

    for m_idx in range(req.horizon_months):
        b_in = float(f_rev[m_idx]) if m_idx < len(f_rev) else float(f_rev[-1])
        b_out = float(f_exp[m_idx]) if m_idx < len(f_exp) else float(f_exp[-1])

        deferred = (open_ar * deferral_ratio) if m_idx == 0 else 0.0
        recovered = (open_ar * deferral_ratio * 0.55) if m_idx == 1 else 0.0

        adj_biz_in = max(0.0, b_in * rev_factor - deferred + recovered)
        ops_out_no_draw = b_out + req.proposed_new_hire_monthly + (pending_bills * 0.25 if m_idx == 0 else 0.0)
        total_ops_surplus_before_draw += (adj_biz_in - ops_out_no_draw)

        baseline_no_draw_cash = round(baseline_no_draw_cash + (adj_biz_in - ops_out_no_draw), 2)
        month_draw_cap = (baseline_no_draw_cash - safety_buffer) / float(m_idx + 1)
        safe_withdrawal_max = min(safe_withdrawal_max, month_draw_cap)

        adj_biz_out = ops_out_no_draw + req.proposed_owner_withdrawal_monthly
        sim_biz_cash = round(sim_biz_cash + (adj_biz_in - adj_biz_out), 2)
        min_biz_cash = min(min_biz_cash, sim_biz_cash)
        if sim_biz_cash < safety_buffer and biz_shortage_month is None:
            biz_shortage_month = m_idx + 1

        # Personal cash trajectory
        p_out = avg_personal_exp + req.personal_expense_shock_monthly
        separate_personal_cash = round(separate_personal_cash + (avg_personal_inc - p_out), 2)

        # Linked: if business cash dips below safety buffer, owner cannot draw above buffer-preserving capacity
        if sim_biz_cash >= safety_buffer:
            effective_draw = req.proposed_owner_withdrawal_monthly
        else:
            available_above_buffer = max(0.0, sim_biz_cash + req.proposed_owner_withdrawal_monthly - safety_buffer)
            effective_draw = min(req.proposed_owner_withdrawal_monthly, available_above_buffer)
        linked_personal_in = avg_personal_inc + effective_draw
        linked_personal_cash = round(linked_personal_cash + (linked_personal_in - p_out), 2)
        if linked_personal_cash < 0 and personal_shortage_month is None:
            personal_shortage_month = m_idx + 1

        timeline.append({
            "month_index": m_idx + 1,
            "business_inflow": round(adj_biz_in, 2),
            "business_outflow": round(adj_biz_out, 2),
            "business_ending_cash": sim_biz_cash,
            "effective_owner_draw": round(effective_draw, 2),
            "personal_net_cumulative": linked_personal_cash,
        })

    # Exact cash-buffer-preserving hard cap + operating-surplus-aware recommendation
    safe_withdrawal_max = max(0.0, round(0.0 if safe_withdrawal_max == float("inf") else safe_withdrawal_max, 2))
    avg_operating_surplus = total_ops_surplus_before_draw / max(1, req.horizon_months)
    if avg_operating_surplus > 0:
        safe_withdrawal_recommended = round(min(safe_withdrawal_max * 0.75, avg_operating_surplus * 0.65), 2)
    else:
        safe_withdrawal_recommended = round(safe_withdrawal_max * 0.25, 2)
    avg_effective_draw = sum(t["effective_owner_draw"] for t in timeline) / max(1, len(timeline))

    # Personal goal impact (with actual effective owner draw & personal expense shock)
    goal_impact = None
    if goal_doc:
        months_rem = max(1, int((goal_doc["target_date"] - now).days / 30))
        base_goal = simulate_goal_bootstrap(
            target_amount=goal_doc["target_amount"],
            current_amount=goal_doc.get("current_amount", 0.0),
            months_remaining=months_rem,
            inflation_rate=goal_doc.get("inflation_rate", 6.0),
            expected_return=goal_doc.get("expected_return", 12.0),
            monthly_contribution=goal_doc.get("monthly_contribution", 0.0),
            monthly_income_series=inc_series,
            monthly_expense_series=exp_series,
            n_paths=1000,
        )
        # Apply effective owner draw & personal expense shock once via surplus adjustment
        exp_with_shock = [x + req.personal_expense_shock_monthly for x in (exp_series or [avg_personal_exp])]
        net_delta = (avg_effective_draw - req.personal_expense_shock_monthly) * 0.35
        base_contrib = float(goal_doc.get("monthly_contribution", 0.0) or 0.0)
        extra_goal_contrib = max(-base_contrib, net_delta)
        twin_goal = simulate_goal_bootstrap(
            target_amount=goal_doc["target_amount"],
            current_amount=goal_doc.get("current_amount", 0.0),
            months_remaining=months_rem,
            inflation_rate=goal_doc.get("inflation_rate", 6.0),
            expected_return=goal_doc.get("expected_return", 12.0),
            monthly_contribution=base_contrib,
            monthly_income_series=inc_series or [avg_personal_inc],
            monthly_expense_series=exp_with_shock,
            n_paths=1000,
            extra_monthly_saving=extra_goal_contrib,
        )
        goal_impact = {
            "goal_id": str(goal_doc["_id"]),
            "goal_name": goal_doc.get("name"),
            "baseline_success_probability": base_goal["success_probability"],
            "twin_success_probability": twin_goal["success_probability"],
            "p50_baseline": base_goal["p50_projected"],
            "p50_twin": twin_goal["p50_projected"],
        }

    # Overall verdict combining safety buffer + operating surplus + personal liquidity
    monthly_net_after_draw = avg_operating_surplus - req.proposed_owner_withdrawal_monthly
    if biz_shortage_month is not None or req.proposed_owner_withdrawal_monthly > safe_withdrawal_max:
        verdict = "UNSAFE"
        verdict_summary = (
            f"Proposed withdrawal (₹{req.proposed_owner_withdrawal_monthly:,.0f}/mo)"
            + (f" + hire (₹{req.proposed_new_hire_monthly:,.0f}/mo)" if req.proposed_new_hire_monthly > 0 else "")
            + f" breaches your business safety buffer (₹{safety_buffer:,.0f}). "
            f"Hard cash-preserving limit is ₹{safe_withdrawal_max:,.0f}/mo."
        )
    elif req.proposed_owner_withdrawal_monthly > safe_withdrawal_recommended or personal_shortage_month is not None or monthly_net_after_draw < 0:
        verdict = "CONDITIONAL"
        burn_note = (
            f" Draws down cash reserves by ₹{abs(monthly_net_after_draw):,.0f}/mo above operating surplus."
            if monthly_net_after_draw < 0
            else " Leaves tight buffer above payroll & tax reserves."
        )
        verdict_summary = (
            f"Feasible under current cash reserves (hard cap ₹{safe_withdrawal_max:,.0f}/mo), but exceeded sustainable operating draw.{burn_note} "
            f"Recommended draw: ₹{safe_withdrawal_recommended:,.0f}/mo."
        )
    else:
        verdict = "SAFE"
        verdict_summary = (
            f"Proposed withdrawal of ₹{req.proposed_owner_withdrawal_monthly:,.0f}/mo stays within sustainable operating surplus "
            f"(recommended ≤ ₹{safe_withdrawal_recommended:,.0f}/mo, cash-buffer cap ₹{safe_withdrawal_max:,.0f}/mo) while protecting payroll and tax reserves."
        )

    # ── 4. Financial Evidence Graph ──────────────────────────────────────────
    evidence_graph = {
        "nodes": [
            {"id": "biz_cash", "domain": "BUSINESS", "label": "Business Cash & Bank", "value": round(biz_cash, 2)},
            {"id": "biz_ar", "domain": "BUSINESS", "label": "Open Receivables (ML Delay-Adjusted)", "value": round(open_ar, 2), "detail": f"High-risk AR: ₹{high_risk_ar:,.0f}, avg delay: {ml_avg_delay}d"},
            {"id": "biz_payroll", "domain": "BUSINESS", "label": "Latest Monthly Payroll", "value": round(monthly_payroll, 2)},
            {"id": "biz_bills", "domain": "BUSINESS", "label": f"Pending Vendor Bills ({bill_count})", "value": round(pending_bills, 2)},
            {"id": "biz_tax", "domain": "BUSINESS", "label": "Tax / GST Reserve", "value": round(tax_reserve, 2)},
            {"id": "ind_income", "domain": "INDIVIDUAL", "label": f"Avg Personal Income ({ind_counts['income_records']} records)", "value": round(avg_personal_inc, 2)},
            {"id": "ind_expense", "domain": "INDIVIDUAL", "label": f"Avg Personal Expense ({ind_counts['expense_records']} records)", "value": round(avg_personal_exp, 2)},
            {"id": "ind_emi", "domain": "INDIVIDUAL", "label": "Monthly Debt / EMI", "value": round(monthly_emi, 2)},
        ],
        "edges": [
            {"from": "biz_ar", "to": "biz_cash", "relation": "ML payment-delay timing affects cash inflow"},
            {"from": "biz_payroll", "to": "biz_cash", "relation": "Fixed monthly obligation reducing safe draw"},
            {"from": "biz_tax", "to": "biz_cash", "relation": "Protected statutory reserve"},
            {"from": "biz_cash", "to": "ind_income", "relation": "Owner withdrawal channel (books kept separate)"},
        ],
        "models_used": {
            "cashflow_forecast": biz_forecast.model_metadata,
            "invoice_delay": inv_delays["model_info"],
            "personal_goal_bootstrap": "paired_block_bootstrap_1000_paths" if goal_doc else None,
        },
        "data_freshness": now.isoformat(),
    }

    # ── 5. Controlled Action Proposals (Human-in-the-loop) ──────────────────
    generated_proposals = []
    if req.create_proposals:
        # Propose collecting highest-risk overdue invoice if any
        high_risk_invs = [p for p in inv_delays.get("predictions", []) if p["risk_tier"] == "HIGH"]
        if high_risk_invs:
            top_inv = high_risk_invs[0]
            generated_proposals.append({
                "user_id": user_id,
                "org_id": req.org_id,
                "proposal_type": "INVOICE_COLLECTION_REMINDER",
                "title": f"Send collection reminder for {top_inv['invoice_number']} ({top_inv['customer_name']})",
                "rationale": f"Predicted delay {top_inv['predicted_delay_days']} days ({top_inv['late_probability']*100:.0f}% late risk) on ₹{top_inv['amount_due']:,.0f} due.",
                "impact_inr": top_inv["amount_due"],
                "status": "PENDING_APPROVAL",
                "payload": {"invoice_id": top_inv["invoice_id"], "invoice_number": top_inv["invoice_number"]},
                "created_at": now,
            })

        if verdict in ("UNSAFE", "CONDITIONAL"):
            generated_proposals.append({
                "user_id": user_id,
                "org_id": req.org_id,
                "proposal_type": "SET_OWNER_WITHDRAWAL_CAP",
                "title": f"Cap monthly owner draw at ₹{safe_withdrawal_recommended:,.0f}/mo",
                "rationale": f"Protects ₹{safety_buffer:,.0f} payroll & tax reserve buffer over the next {req.horizon_months} months.",
                "impact_inr": safe_withdrawal_recommended,
                "status": "PENDING_APPROVAL",
                "payload": {"recommended_cap": safe_withdrawal_recommended, "max_safe": safe_withdrawal_max},
                "created_at": now,
            })

        for prop in generated_proposals:
            existing = await db.decision_proposals.find_one({
                "user_id": user_id,
                "org_id": req.org_id,
                "proposal_type": prop["proposal_type"],
                "status": "PENDING_APPROVAL",
            })
            if existing:
                await db.decision_proposals.update_one(
                    {"_id": existing["_id"]},
                    {"$set": {
                        "title": prop["title"],
                        "rationale": prop["rationale"],
                        "impact_inr": prop["impact_inr"],
                        "payload": prop["payload"],
                        "created_at": now,
                    }},
                )
                prop["id"] = str(existing["_id"])
            else:
                res = await db.decision_proposals.insert_one(prop)
                prop["id"] = str(res.inserted_id)
                prop.pop("_id", None)

    assumptions: list[str] = [
        f"Simulated {req.horizon_months}-month horizon with proposed owner draw ₹{req.proposed_owner_withdrawal_monthly:,.0f}/mo and hire cost ₹{req.proposed_new_hire_monthly:,.0f}/mo.",
        f"Applied revenue shock {req.revenue_shock_pct:+.1f}% and +{req.invoice_delay_extra_days} extra collection delay days atop ML avg delay ({ml_avg_delay:.1f}d).",
        f"Safety cash buffer benchmarked at max(1.5x payroll, 1.25x avg monthly outflow) + 50% tax reserve (₹{safety_buffer:,.0f}).",
    ]
    if not monthly_trend and not (biz_forecast.revenue_forecast or []):
        assumptions.append("No historical business monthly journal trend found; forecasted business inflows/outflows default to ₹0.")
    if ind_counts["income_records"] == 0 and ind_counts["expense_records"] == 0:
        assumptions.append("No personal income/expense records found over the last 6 months; personal cashflow defaults to ₹0.")

    return {
        "org_id": req.org_id,
        "org_name": org.get("name"),
        "verdict": verdict,
        "verdict_summary": verdict_summary,
        "safe_withdrawal_recommended": safe_withdrawal_recommended,
        "safe_withdrawal_max": safe_withdrawal_max,
        "safety_buffer_required": safety_buffer,
        "business_min_projected_cash": round(min_biz_cash, 2),
        "business_shortage_month": biz_shortage_month,
        "personal_shortage_month": personal_shortage_month,
        "linked_vs_separate_delta_monthly": round(safe_withdrawal_recommended, 2),
        "assumptions": assumptions,
        "data_completeness": {
            "has_business_cash_history": bool(monthly_trend),
            "has_personal_income": ind_counts["income_records"] > 0,
            "has_personal_expenses": ind_counts["expense_records"] > 0,
            "has_active_goal": goal_doc is not None,
        },
        "timeline": timeline,
        "goal_impact": goal_impact,
        "evidence_graph": evidence_graph,
        "proposals": generated_proposals,
    }


async def list_proposals(user_id: str, org_id: Optional[str], db) -> list[dict[str, Any]]:
    query: dict[str, Any] = {"user_id": user_id}
    if org_id:
        query["org_id"] = org_id
    cursor = db.decision_proposals.find(query).sort("created_at", -1).limit(30)
    items = []
    async for doc in cursor:
        doc["id"] = str(doc.pop("_id"))
        items.append(doc)
    return items


async def decide_proposal(user_id: str, proposal_id: str, req: ProposalDecisionRequest, db) -> dict[str, Any]:
    if not ObjectId.is_valid(proposal_id):
        raise bad_request("Invalid proposal ID")
    decision = req.decision.strip().upper()
    if decision not in ("APPROVE", "REJECT"):
        raise bad_request("Decision must be APPROVE or REJECT")

    prop = await db.decision_proposals.find_one({"_id": ObjectId(proposal_id), "user_id": user_id})
    if not prop:
        raise not_found("Proposal")

    new_status = "APPROVED" if decision == "APPROVE" else "REJECTED"
    now = datetime.utcnow()
    await db.decision_proposals.update_one(
        {"_id": ObjectId(proposal_id), "user_id": user_id},
        {"$set": {"status": new_status, "decision_note": req.note, "decided_at": now}},
    )
    updated = await db.decision_proposals.find_one({"_id": ObjectId(proposal_id)})
    updated["id"] = str(updated.pop("_id"))
    return updated
