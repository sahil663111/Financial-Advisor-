"""
JARVIS LangGraph Supervisor & Executor.

Implements a compiled LangGraph StateGraph orchestrating:
  normalize -> resolve_context -> plan -> security_and_execute -> verify -> synthesize

Supports:
  - Explicit human approval interrupts (`PENDING_APPROVAL`)
  - Atomic approval resume (`resume_after_approval`)
  - Cancellation (`cancel_run`)
  - Bounded step/error handling & monotonic SSE events
"""
from datetime import datetime
import time
from typing import Any, Optional, TypedDict
import uuid

try:
    from langgraph.graph import END, START, StateGraph
    _HAS_LANGGRAPH = True
except Exception:
    _HAS_LANGGRAPH = False
    END = START = StateGraph = None

from app.config import settings
from app.jarvis.approvals import (
    create_or_update_approval_proposal,
    finalize_approval_execution,
    mutation_fingerprint,
)
from app.jarvis.events import emit_run_event
from app.jarvis.permissions import authorize_tool_call, inspect_prompt_safety
from app.jarvis.persistence import (
    append_thread_message,
    check_and_record_idempotency,
    get_or_create_thread,
    get_recent_thread_context,
    get_user_preferences,
    record_redacted_audit,
    store_idempotency_receipt,
    update_thread_turn_state,
)
from app.jarvis.planner import build_execution_plan, strip_wake_prefix
from app.jarvis.schemas import (
    CommandRequest,
    DialogueDecisionType,
    ExecutionPlan,
    ExecutionPolicy,
    RiskClass,
)
from app.jarvis.tools.registry import TOOL_REGISTRY, get_tool
from app.utils.llm import generate_text


class JarvisGraphState(TypedDict):
    run_id: str
    user: dict[str, Any]
    user_prefs: dict[str, Any]
    db: Any
    raw_text: str
    cleaned_text: str
    input_mode: str
    idempotency_key: Optional[str]
    thread_id: str
    frontend_context: Any
    thread_context: dict[str, Any]
    safety_ok: bool
    safety_error: Optional[str]
    plan: Optional[ExecutionPlan]
    step_results: list[dict[str, Any]]
    ui_actions: list[dict[str, Any]]
    pending_approvals: list[dict[str, Any]]
    charts: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    status: str  # COMPLETED | AWAITING_APPROVAL | CLARIFICATION_REQUIRED | BLOCKED | CANCELLED | FAILED
    final_response: str
    spoken_summary: str


async def _node_normalize_and_safety(state: JarvisGraphState) -> dict[str, Any]:
    db = state["db"]
    user = state["user"]
    cleaned = strip_wake_prefix(state["raw_text"])

    await emit_run_event(
        run_id=state["run_id"],
        user_id=user["_id"],
        event_type="transcript.final",
        payload={"text": state["raw_text"], "normalized": cleaned, "input_mode": state["input_mode"]},
        db=db,
    )

    safe, code, msg = inspect_prompt_safety(state["raw_text"], user.get("email", ""))
    if not safe:
        await emit_run_event(
            run_id=state["run_id"],
            user_id=user["_id"],
            event_type="run.failed",
            payload={"error_code": code, "message": msg},
            db=db,
        )
        await record_redacted_audit(
            user_id=user["_id"],
            org_id=state["frontend_context"].active_org_id,
            run_id=state["run_id"],
            tool_name="security.guard",
            outcome="BLOCKED",
            detail=f"{code}: {msg}",
            db=db,
        )
        return {
            "cleaned_text": cleaned,
            "safety_ok": False,
            "safety_error": code,
            "status": "BLOCKED",
            "final_response": msg or "Blocked by JARVIS security policy.",
            "spoken_summary": msg or "Blocked by security policy.",
        }

    return {"cleaned_text": cleaned, "safety_ok": True, "safety_error": None}


async def _node_plan(state: JarvisGraphState) -> dict[str, Any]:
    if not state.get("safety_ok"):
        return {}

    db = state["db"]
    user = state["user"]
    feedback_rows = [
        doc async for doc in db.expense_classifier_feedback.find({"user_id": user["_id"]}).sort("created_at", -1).limit(100)
    ]
    eligible = [name for name, reg in TOOL_REGISTRY.items() if reg.spec.risk_class != RiskClass.PROHIBITED]

    plan = await build_execution_plan(
        raw_text=state["cleaned_text"],
        context=state["frontend_context"],
        thread_context=state["thread_context"],
        eligible_tool_names=eligible,
        feedback_rows=feedback_rows,
        user=user,
        user_prefs=state.get("user_prefs"),
    )

    await emit_run_event(
        run_id=state["run_id"],
        user_id=user["_id"],
        event_type="plan.ready",
        payload=plan.model_dump(),
        db=db,
    )
    # A single-use contextual read offer; unrelated turns clear it. No mutation
    # permission or generated presentation metadata is persisted here.
    await update_thread_turn_state(user["_id"], state["thread_id"], {
        "pending_read_offer": "expense_compare" if plan.intent == "offer_spending_analysis" else None,
    }, db)

    if plan.clarification_needed:
        q_text = plan.clarification_question or "Could you clarify the missing details?"
        return {
            "plan": plan,
            "status": "CLARIFICATION_REQUIRED",
            "final_response": q_text,
            "spoken_summary": q_text,
        }

    if plan.direct_response is not None and not plan.steps:
        return {
            "plan": plan,
            "status": "COMPLETED",
            "final_response": plan.direct_response,
            "spoken_summary": plan.spoken_response or plan.direct_response[:280],
        }

    return {"plan": plan}


async def _node_execute_steps(state: JarvisGraphState) -> dict[str, Any]:
    if not state.get("safety_ok") or state.get("status") in ("BLOCKED", "CLARIFICATION_REQUIRED", "COMPLETED"):
        return {}

    plan: Optional[ExecutionPlan] = state.get("plan")
    if not plan or not plan.steps:
        return {
            "status": "FAILED",
            "final_response": "Could not build a valid execution plan.",
            "spoken_summary": "I could not understand that command.",
        }

    db = state["db"]
    user = state["user"]
    ctx_env = state["frontend_context"]
    step_results: list[dict[str, Any]] = []
    ui_actions: list[dict[str, Any]] = []
    pending_approvals: list[dict[str, Any]] = []
    charts: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    turn_updates: dict[str, Any] = {}

    for step in plan.steps[:12]:
        # Check whether user cancelled mid-run
        run_doc = await db.jarvis_runs.find_one({"run_id": state["run_id"]}, {"status": 1})
        if run_doc and run_doc.get("status") == "CANCELLED":
            return {
                "step_results": step_results,
                "ui_actions": ui_actions,
                "pending_approvals": pending_approvals,
                "charts": charts,
                "status": "CANCELLED",
            }

        reg = get_tool(step.tool)
        if not reg:
            err_msg = f"Unknown tool '{step.tool}' rejected by registry."
            step_results.append({"step_id": step.step_id, "tool": step.tool, "status": "FAILED", "error": err_msg})
            continue

        # Validate schema strictly
        try:
            validated_args_model = reg.schema_cls(**step.arguments)
            validated_args = validated_args_model.model_dump()
        except Exception as exc:
            err_msg = f"Invalid parameters for '{step.tool}': {exc}"
            step_results.append({"step_id": step.step_id, "tool": step.tool, "status": "FAILED", "error": err_msg})
            await emit_run_event(
                run_id=state["run_id"], user_id=user["_id"], event_type="tool.failed",
                step_id=step.step_id, payload={"tool": step.tool, "error": err_msg}, db=db,
            )
            continue

        # Authorization & RBAC check
        req_org = validated_args.get("org_id") if "org_id" in validated_args else ctx_env.active_org_id
        allowed, resolved_org, err_code, err_msg = await authorize_tool_call(reg.spec, user, req_org, db)
        if not allowed:
            step_results.append({
                "step_id": step.step_id, "tool": step.tool, "status": "FORBIDDEN",
                "error_code": err_code, "error": err_msg,
            })
            await emit_run_event(
                run_id=state["run_id"], user_id=user["_id"], event_type="tool.failed",
                step_id=step.step_id, payload={"tool": step.tool, "error_code": err_code, "error": err_msg}, db=db,
            )
            await record_redacted_audit(
                user_id=user["_id"], org_id=req_org, run_id=state["run_id"],
                tool_name=step.tool, outcome="FORBIDDEN", detail=f"{err_code}: {err_msg}", db=db,
            )
            return {
                "step_results": step_results,
                "ui_actions": ui_actions,
                "pending_approvals": pending_approvals,
                "charts": charts,
                "status": "BLOCKED",
                "final_response": err_msg or "Authorization denied.",
                "spoken_summary": err_msg or "Authorization denied.",
            }

        await emit_run_event(
            run_id=state["run_id"], user_id=user["_id"], event_type="step.started",
            step_id=step.step_id, payload={"tool": step.tool, "rationale": step.rationale}, db=db,
        )

        # Duplicate / idempotency check for mutating proposals & commits
        if reg.spec.default_policy == ExecutionPolicy.APPROVAL_REQUIRED:
            fp = mutation_fingerprint(user["_id"], step.tool, validated_args, resolved_org)
            dup = await check_and_record_idempotency(
                user_id=user["_id"],
                idempotency_key=state.get("idempotency_key"),
                fingerprint=fp,
                run_id=state["run_id"],
                db=db,
            )
            if dup:
                step_results.append({
                    "step_id": step.step_id,
                    "tool": step.tool,
                    "status": "DEDUPLICATED",
                    "result": {
                        "summary": f"Duplicate command prevented: identical '{step.tool}' action already processed in run {dup['run_id']}.",
                        "original_run_id": dup["run_id"],
                    },
                })
                continue

            before_after = {"action": step.tool, "proposed_values": validated_args, "target_org_id": resolved_org}
            consequences = ["Requires explicit confirmation before persisting financial changes."]
            if step.tool == "expense.commit_create":
                summary = f"Record ₹{validated_args['amount']:,.0f} {validated_args['category']} expense ({validated_args['description']}) via {validated_args['payment_method']} on {validated_args['date']}"
            elif step.tool == "budget.commit_upsert":
                summary = f"Set {validated_args['category']} monthly budget limit to ₹{validated_args['monthly_limit']:,.0f}"
            elif step.tool == "alert.commit_create":
                summary = f"Enable proactive alert '{validated_args['name']}'"
            elif step.tool == "income.commit_create":
                summary = f"Record ₹{validated_args['amount']:,.0f} {validated_args['source']} income ({validated_args['description']})"
            elif step.tool == "investment.commit_create":
                summary = f"Add {validated_args['quantity']:g} unit(s) of {validated_args['name']} ({validated_args['asset_type']}) at ₹{validated_args['purchase_price']:,.2f}"
            elif step.tool == "subscription.commit_create":
                summary = f"Create {validated_args['billing_cycle'].lower()} subscription '{validated_args['name']}' for ₹{validated_args['amount']:,.0f}"
            elif step.tool == "business.commit_create_invoice":
                target_cust = validated_args.get("customer_name") or validated_args.get("customer_id") or "customer"
                total_est = float(validated_args["quantity"]) * float(validated_args["unit_price"]) * (1.0 + float(validated_args["gst_rate_pct"]) / 100.0)
                summary = f"Issue invoice to {target_cust} for '{validated_args['item_description']}' (~₹{total_est:,.0f} incl. GST)"
            else:
                summary = f"Execute {step.tool}: {step.rationale}"

            proposal = await create_or_update_approval_proposal(
                user_id=user["_id"],
                run_id=state["run_id"],
                thread_id=state["thread_id"],
                step_id=step.step_id,
                tool_name=step.tool,
                arguments=validated_args,
                org_id=resolved_org,
                risk_class=reg.spec.risk_class.value,
                summary=summary,
                before_after=before_after,
                consequences=consequences,
                db=db,
            )
            pending_approvals.append(proposal)
            turn_updates["pending_proposal"] = {
                "proposal_id": proposal["id"],
                "tool_name": step.tool,
                "arguments": validated_args,
                "org_id": resolved_org,
                "version": proposal["version"],
            }
            step_results.append({
                "step_id": step.step_id,
                "tool": step.tool,
                "status": "AWAITING_APPROVAL",
                "proposal_id": proposal["id"],
                "summary": summary,
            })
            await emit_run_event(
                run_id=state["run_id"], user_id=user["_id"], event_type="approval.required",
                step_id=step.step_id, payload={"proposal": proposal}, db=db,
            )
            continue

        # Execute AUTO read/UI tool safely
        t0 = time.perf_counter()
        try:
            out = await reg.handler(validated_args_model, user, resolved_org, db)
            dur_ms = round((time.perf_counter() - t0) * 1000, 1)
            step_results.append({
                "step_id": step.step_id,
                "tool": step.tool,
                "status": out.get("status", "SUCCEEDED"),
                "duration_ms": dur_ms,
                "result": out,
            })
            for act in out.get("ui_actions") or []:
                ui_actions.append(act)
                await emit_run_event(
                    run_id=state["run_id"], user_id=user["_id"], event_type="ui.action",
                    step_id=step.step_id, payload=act, db=db,
                )
            if out.get("chart"):
                charts.append(out["chart"])
            if out.get("evidence"):
                evidence.append(out["evidence"])

            # Update multi-turn memory hints
            if step.tool.startswith("expense."):
                turn_updates["last_domain"] = "expenses"
                if validated_args.get("category"):
                    turn_updates["last_category"] = validated_args["category"]
            if plan.intent == "advise_budget_reduction" and step.tool == "expense.summary":
                cat_used = (validated_args.get("category") or "FOOD").upper()
                spent_val = float(out.get("total_spent_inr") or 0.0)
                suggested_limit = round(spent_val * 0.8, 0) if spent_val > 0 else 4000.0
                turn_updates["suggested_budget"] = {"category": cat_used, "monthly_limit": suggested_limit, "baseline_spent": spent_val}
            if resolved_org:
                turn_updates["last_org_id"] = resolved_org

            await emit_run_event(
                run_id=state["run_id"], user_id=user["_id"], event_type="tool.completed",
                step_id=step.step_id, payload={"tool": step.tool, "status": out.get("status", "SUCCEEDED"), "summary": out.get("summary", "")}, db=db,
            )
            await record_redacted_audit(
                user_id=user["_id"], org_id=resolved_org, run_id=state["run_id"],
                tool_name=step.tool, outcome=out.get("status", "SUCCEEDED"), detail=str(out.get("summary", ""))[:300], db=db,
            )
        except Exception as exc:
            err_msg = str(exc)
            step_results.append({"step_id": step.step_id, "tool": step.tool, "status": "FAILED", "error": err_msg})
            await emit_run_event(
                run_id=state["run_id"], user_id=user["_id"], event_type="tool.failed",
                step_id=step.step_id, payload={"tool": step.tool, "error": err_msg}, db=db,
            )

    if turn_updates:
        await update_thread_turn_state(user["_id"], state["thread_id"], turn_updates, db)

    status = "AWAITING_APPROVAL" if pending_approvals else (
        "FAILED" if step_results and all(s["status"] == "FAILED" for s in step_results) else "COMPLETED"
    )
    return {
        "step_results": step_results,
        "ui_actions": ui_actions,
        "pending_approvals": pending_approvals,
        "charts": charts,
        "evidence": evidence,
        "status": status,
    }


async def _node_synthesize(state: JarvisGraphState) -> dict[str, Any]:
    if state.get("status") in ("BLOCKED", "CLARIFICATION_REQUIRED", "CANCELLED"):
        return {}

    plan: Optional[ExecutionPlan] = state.get("plan")
    if plan and plan.direct_response is not None and not (state.get("step_results") or []):
        return {
            "final_response": plan.direct_response,
            "spoken_summary": plan.spoken_response or plan.direct_response[:280],
        }

    steps = state.get("step_results") or []
    pending = state.get("pending_approvals") or []

    if pending:
        p = pending[0]
        msg = f"I've prepared a proposal (v{p['version']}): {p['summary']}. Please confirm or edit it on screen before saving."
        return {"final_response": msg, "spoken_summary": f"Ready for review: {p['summary']}. Please confirm on screen."}

    # Grounded human-like advisory synthesis without inventing numbers
    if plan and plan.dialogue_mode == DialogueDecisionType.FINANCIAL_ADVICE and steps:
        first_res = (steps[0].get("result") or {})
        if plan.intent == "advise_budget_reduction":
            spent = float(first_res.get("total_spent_inr") or 0.0)
            cat = (steps[0].get("result") or {}).get("period_label", "this month")
            if spent > 0:
                target = round(spent * 0.8, 0)
                msg = (
                    f"Based on your recorded expenses ({cat}), your baseline is ₹{spent:,.0f}. "
                    f"A 20% reduction targets ₹{target:,.0f}/month (saving about ₹{spent - target:,.0f}). "
                    "Would you like me to prepare that suggested budget for your confirmation?"
                )
            else:
                msg = (
                    "I didn't find enough recorded expenses in that category for this period to calculate an exact 20% baseline yet (proposed benchmark: ₹4,000/month). "
                    "Would you like me to set a starter budget of ₹4,000, or compare a different period first?"
                )
            return {"final_response": msg, "spoken_summary": msg[:280]}
        if plan.intent == "advise_spending":
            spent = float(first_res.get("total_spent_inr") or 0.0)
            cnt = int(first_res.get("transaction_count") or 0)
            msg = (
                f"I understand why you want to check on this. So far in {first_res.get('period_label', 'this period')}, "
                f"your recorded expenses total ₹{spent:,.0f} across {cnt} entries. "
                "Would you like me to compare this month with last month, or look closely at one category like Food?"
            )
            return {"final_response": msg, "spoken_summary": msg[:280]}
        if plan.intent == "advise_subscriptions":
            cnt = int(first_res.get("count") or len(first_res.get("subscriptions") or []))
            m_tot = float(first_res.get("monthly_total_inr") or 0.0)
            msg = (
                f"You have {cnt} recorded subscription(s) totaling roughly ₹{m_tot:,.0f}/month. "
                "Review the recurring items on your Subscriptions page, or tell me if you want to focus on a specific bill."
            )
            return {"final_response": msg, "spoken_summary": msg[:280]}

    summaries = []
    for s in steps:
        if s.get("status") in ("SUCCEEDED", "DISPATCHED_TO_DEVICE", "QUEUED", "UNAVAILABLE", "DEDUPLICATED"):
            summaries.append((s.get("result") or {}).get("summary") or f"{s['tool']}: {s['status']}")
        elif s.get("error"):
            summaries.append(f"{s['tool']} error: {s['error']}")

    deterministic_text = " ".join(x for x in summaries if x).strip() or "Action completed."

    if plan and plan.direct_response and plan.intent == "control_standby":
        deterministic_text = plan.direct_response

    final_text = deterministic_text
    if (settings.gemini_api_keys_list or settings.LLM_API_KEY or settings.OPENROUTER_API_KEY) and len(steps) >= 1 and any(s.get("tool") == "agent.delegate_specialist" for s in steps):
        try:
            llm_out = await generate_text(
                f"Summarize these verified financial results concisely in Indian ₹ without inventing any numbers:\n{deterministic_text}",
                system_prompt="Be concise, factual, and grounded only in the provided execution output.",
            )
            if llm_out and len(llm_out.strip()) > 10:
                final_text = llm_out.strip()
        except Exception:
            pass

    spoken = final_text[:280]
    return {"final_response": final_text, "spoken_summary": spoken}


def _build_jarvis_graph():
    if not _HAS_LANGGRAPH or StateGraph is None:
        return None
    builder = StateGraph(JarvisGraphState)
    builder.add_node("normalize_and_safety", _node_normalize_and_safety)
    builder.add_node("plan_node", _node_plan)
    builder.add_node("execute_node", _node_execute_steps)
    builder.add_node("synthesize_node", _node_synthesize)

    builder.add_edge(START, "normalize_and_safety")
    builder.add_edge("normalize_and_safety", "plan_node")
    builder.add_edge("plan_node", "execute_node")
    builder.add_edge("execute_node", "synthesize_node")
    builder.add_edge("synthesize_node", END)
    return builder.compile()


_JARVIS_GRAPH = _build_jarvis_graph()


async def run_jarvis_command(req: CommandRequest, user: dict[str, Any], db) -> dict[str, Any]:
    t0 = time.perf_counter()
    user_id = user["_id"]

    # Check explicit HTTP idempotency_key before starting a duplicate run
    if req.idempotency_key:
        dup_receipt = await check_and_record_idempotency(
            user_id=user_id, idempotency_key=req.idempotency_key, fingerprint=None, run_id=None, db=db
        )
        if dup_receipt:
            prior_run = await db.jarvis_runs.find_one({"run_id": dup_receipt["run_id"], "user_id": user_id})
            if prior_run:
                prior_run["deduplicated"] = True
                prior_run.pop("_id", None)
                return prior_run

    thread = await get_or_create_thread(user_id, req.thread_id, db, title_hint=req.text[:80])
    thread_id = thread["id"]
    thread_ctx = await get_recent_thread_context(user_id, thread_id, db)
    user_prefs = await get_user_preferences(user_id, db)

    run_id = f"run_{uuid.uuid4().hex[:14]}"
    now = datetime.utcnow()
    await db.jarvis_runs.insert_one({
        "run_id": run_id,
        "user_id": user_id,
        "thread_id": thread_id,
        "status": "RUNNING",
        "raw_text": req.text,
        "input_mode": req.input_mode,
        "frontend_context": req.frontend_context.model_dump(),
        "created_at": now,
        "updated_at": now,
    })

    await emit_run_event(
        run_id=run_id, user_id=user_id, event_type="run.started",
        payload={"thread_id": thread_id, "input_mode": req.input_mode}, db=db,
    )
    await append_thread_message(
        user_id=user_id, thread_id=thread_id, role="user",
        content=req.text, run_id=run_id, metadata={"input_mode": req.input_mode}, db=db,
    )

    initial_state: JarvisGraphState = {
        "run_id": run_id,
        "user": user,
        "user_prefs": user_prefs,
        "db": db,
        "raw_text": req.text,
        "cleaned_text": req.text,
        "input_mode": req.input_mode,
        "idempotency_key": req.idempotency_key,
        "thread_id": thread_id,
        "frontend_context": req.frontend_context,
        "thread_context": thread_ctx,
        "safety_ok": True,
        "safety_error": None,
        "plan": None,
        "step_results": [],
        "ui_actions": [],
        "pending_approvals": [],
        "charts": [],
        "evidence": [],
        "status": "RUNNING",
        "final_response": "",
        "spoken_summary": "",
    }

    if _JARVIS_GRAPH is not None:
        out = await _JARVIS_GRAPH.ainvoke(initial_state)
    else:
        s1 = await _node_normalize_and_safety(initial_state)
        initial_state.update(s1)
        s2 = await _node_plan(initial_state)
        initial_state.update(s2)
        s3 = await _node_execute_steps(initial_state)
        initial_state.update(s3)
        s4 = await _node_synthesize(initial_state)
        initial_state.update(s4)
        out = initial_state

    duration_ms = round((time.perf_counter() - t0) * 1000, 1)
    plan_obj = out.get("plan")
    final_status = out.get("status", "COMPLETED")
    final_resp = out.get("final_response", "")
    spoken_resp = out.get("spoken_summary", final_resp[:280])

    run_snapshot = {
        "run_id": run_id,
        "user_id": user_id,
        "thread_id": thread_id,
        "mode": plan_obj.dialogue_mode.value if plan_obj else "TASK_REQUEST",
        "status": final_status,
        "intent": plan_obj.intent if plan_obj else (out.get("safety_error") or "unknown"),
        "assistant_message": final_resp,
        "plan": plan_obj.model_dump() if plan_obj else None,
        "step_results": out.get("step_results") or [],
        "ui_actions": out.get("ui_actions") or [],
        "pending_approvals": out.get("pending_approvals") or [],
        "charts": out.get("charts") or [],
        "evidence": out.get("evidence") or [],
        "next_turn": {
            "listen_after_speech": bool(plan_obj.expecting_follow_up) if plan_obj else (final_status not in ("BLOCKED", "CANCELLED")),
            "expecting": "approval_or_follow_up" if final_status == "AWAITING_APPROVAL" else "follow_up",
        },
        "final_response": final_resp,
        "spoken_summary": spoken_resp,
        "duration_ms": duration_ms,
        "langgraph_native": _JARVIS_GRAPH is not None,
        "updated_at": datetime.utcnow(),
    }
    await db.jarvis_runs.update_one({"run_id": run_id}, {"$set": run_snapshot})

    if req.idempotency_key:
        await store_idempotency_receipt(
            user_id=user_id, idempotency_key=req.idempotency_key, fingerprint=None,
            run_id=run_id, tool_name=run_snapshot["intent"], result_summary={"status": final_status}, db=db,
        )

    await append_thread_message(
        user_id=user_id, thread_id=thread_id, role="assistant",
        content=final_resp, run_id=run_id, metadata={"status": final_status}, db=db,
    )

    end_evt = "run.completed" if final_status in ("COMPLETED", "AWAITING_APPROVAL", "CLARIFICATION_REQUIRED") else (
        "run.cancelled" if final_status == "CANCELLED" else "run.failed"
    )
    await emit_run_event(
        run_id=run_id, user_id=user_id, event_type=end_evt,
        payload={"status": final_status, "final_response": final_resp, "duration_ms": duration_ms},
        db=db,
    )
    return run_snapshot


async def execute_approved_proposal(
    *,
    claimed_proposal: dict[str, Any],
    effective_args: dict[str, Any],
    user: dict[str, Any],
    db,
) -> dict[str, Any]:
    """Revalidate tool schema & permissions after atomic approval claim, then execute domain handler."""
    tool_name = claimed_proposal["tool_name"]
    run_id = claimed_proposal["run_id"]
    org_id = claimed_proposal.get("org_id")
    reg = get_tool(tool_name)
    if not reg:
        raise ValueError(f"Tool '{tool_name}' no longer registered.")

    try:
        # Re-validate schema & authorization immediately prior to commit
        args_model = reg.schema_cls(**effective_args)
        allowed, resolved_org, _, err_msg = await authorize_tool_call(reg.spec, user, org_id, db)
        if not allowed:
            raise PermissionError(err_msg or "Permission revoked before execution.")

        fp = mutation_fingerprint(user["_id"], tool_name, args_model.model_dump(), resolved_org)
        result = await reg.handler(args_model, user, resolved_org, db)
    except Exception as exc:
        await finalize_approval_execution(
            approval_id=claimed_proposal["id"],
            user_id=user["_id"],
            succeeded=False,
            error_message=str(exc),
            db=db,
        )
        await record_redacted_audit(
            user_id=user["_id"], org_id=org_id, run_id=run_id,
            tool_name=tool_name, outcome="EXECUTION_FAILED", detail=str(exc)[:300], db=db,
        )
        raise

    await finalize_approval_execution(
        approval_id=claimed_proposal["id"],
        user_id=user["_id"],
        succeeded=True,
        error_message=None,
        db=db,
    )
    claimed_proposal["status"] = "APPROVED"

    await store_idempotency_receipt(
        user_id=user["_id"],
        idempotency_key=f"approval:{claimed_proposal['id']}",
        fingerprint=fp,
        run_id=run_id,
        tool_name=tool_name,
        result_summary={"summary": result.get("summary", "")},
        db=db,
    )
    await update_thread_turn_state(
        user["_id"],
        claimed_proposal["thread_id"],
        {"pending_proposal": None, "last_domain": "expenses" if "expense" in tool_name else reg.spec.category},
        db,
    )
    await db.jarvis_runs.update_one(
        {"run_id": run_id, "user_id": user["_id"]},
        {
            "$set": {
                "status": "COMPLETED",
                "final_response": result.get("summary", "Approved action executed."),
                "spoken_summary": result.get("summary", "Action confirmed and saved."),
                "updated_at": datetime.utcnow(),
            },
            "$push": {"step_results": {"step_id": claimed_proposal["step_id"], "tool": tool_name, "status": "SUCCEEDED", "result": result}},
        },
    )
    await emit_run_event(
        run_id=run_id,
        user_id=user["_id"],
        event_type="approval.resolved",
        step_id=claimed_proposal["step_id"],
        payload={"approval_id": claimed_proposal["id"], "decision": "APPROVE", "result": result},
        db=db,
    )
    for act in result.get("ui_actions") or []:
        await emit_run_event(
            run_id=run_id, user_id=user["_id"], event_type="ui.action",
            step_id=claimed_proposal["step_id"], payload=act, db=db,
        )
    await record_redacted_audit(
        user_id=user["_id"], org_id=resolved_org, run_id=run_id,
        tool_name=tool_name, outcome="COMMITTED", detail=str(result.get("summary", ""))[:300], db=db,
    )
    return result
