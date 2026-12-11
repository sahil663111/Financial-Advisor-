"""
JARVIS Financial OS API Router.
Prefix: /api/v1/jarvis
"""
import asyncio
from datetime import datetime, timedelta
import hashlib
import json
import secrets
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, Header, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.jarvis.alerts import (
    collect_proactive_insights,
    create_alert_rule,
    delete_alert_rule,
    patch_alert_rule,
)
from app.jarvis.approvals import claim_approval_decision, list_pending_approvals
from app.jarvis.capabilities import build_capabilities_manifest
from app.jarvis.events import (
    emit_run_event,
    replay_run_events,
    subscribe_run,
    subscribe_user,
    unsubscribe_run,
    unsubscribe_user,
)
from app.jarvis.orchestrator import execute_approved_proposal, run_jarvis_command
from app.jarvis.persistence import (
    get_or_create_thread,
    get_user_preferences,
    record_redacted_audit,
    upsert_user_preferences,
)
from app.jarvis.schemas import (
    AlertPatchRequest,
    AlertRuleRequest,
    ApprovalDecisionRequest,
    CommandRequest,
    DesktopJobResultRequest,
    DevicePairCompleteRequest,
    PreferencesRequest,
    ThreadCreateRequest,
    UIReceiptRequest,
)
from app.jarvis.voice import issue_voice_session_info
from app.utils.exceptions import bad_request, forbidden, not_found
from app.utils.security import decode_token

router = APIRouter(prefix="/jarvis", tags=["JARVIS - Autonomous System Controller"])


# ── Command Execution & Run State ─────────────────────────────────────────────

@router.post("/commands")
async def submit_jarvis_command(
    body: CommandRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Validate transcript/text + page context, plan, authorize, and execute/stage via LangGraph supervisor."""
    return await run_jarvis_command(body, current_user, db)


@router.get("/ml-router/eval")
async def eval_jarvis_semantic_router(current_user: dict = Depends(get_current_user)):
    """Evaluate offline JARVIS TF-IDF + LogisticRegression semantic intent classifier."""
    from app.jarvis.semantic_router import get_semantic_router
    return get_semantic_router().evaluate_training_corpus()


@router.get("/runs/{run_id}")
async def get_run_snapshot(
    run_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    run_doc = await db.jarvis_runs.find_one({"run_id": run_id})
    if not run_doc:
        raise not_found("JARVIS Run")
    if run_doc.get("user_id") != current_user["_id"]:
        raise forbidden()
    run_doc.pop("_id", None)
    events = await replay_run_events(run_id, current_user["_id"], 0, db)
    run_doc["events"] = events
    return run_doc


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: str,
    since_seq: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Authenticated SSE stream replaying missed events (`since_seq`) and streaming live updates."""
    run_doc = await db.jarvis_runs.find_one({"run_id": run_id})
    if not run_doc:
        raise not_found("JARVIS Run")
    if run_doc.get("user_id") != current_user["_id"]:
        raise forbidden()

    async def _gen():
        past = await replay_run_events(run_id, current_user["_id"], since_seq, db)
        last_seq = since_seq
        for evt in past:
            last_seq = max(last_seq, int(evt["seq"]))
            yield f"id: {evt['seq']}\nevent: {evt['type']}\ndata: {json.dumps(evt, default=str)}\n\n"

        if run_doc.get("status") in ("COMPLETED", "CANCELLED", "FAILED", "BLOCKED"):
            return

        q = subscribe_run(run_id)
        try:
            for _ in range(30):
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=2.0)
                    if int(evt["seq"]) > last_seq:
                        last_seq = int(evt["seq"])
                        yield f"id: {evt['seq']}\nevent: {evt['type']}\ndata: {json.dumps(evt, default=str)}\n\n"
                    if evt["type"] in ("run.completed", "run.cancelled", "run.failed"):
                        break
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            unsubscribe_run(run_id, q)

    return StreamingResponse(_gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
    })


@router.get("/events")
async def stream_user_events(
    current_user: dict = Depends(get_current_user),
):
    """User-wide authenticated SSE feed for live JARVIS updates and proactive alerts."""
    user_id = current_user["_id"]

    async def _gen():
        q = subscribe_user(user_id)
        yield f"data: {json.dumps({'type': 'stream.connected', 'user_id': user_id})}\n\n"
        try:
            for _ in range(15):
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=5.0)
                    yield f"data: {json.dumps(evt, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            unsubscribe_user(user_id, q)

    return StreamingResponse(_gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
    })


@router.websocket("/ws")
async def jarvis_websocket(websocket: WebSocket, token: Optional[str] = Query(default=None)):
    """Authenticated WebSocket channel for real-time JARVIS events & first-message auth handshake."""
    db = get_db()
    auth_token = websocket.headers.get("X-Access-Token") or ""
    if not auth_token and websocket.headers.get("Authorization", "").startswith("Bearer "):
        auth_token = websocket.headers["Authorization"][7:]
    if not auth_token and token:
        auth_token = token

    await websocket.accept()
    if not auth_token:
        try:
            first_raw = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            first_msg = json.loads(first_raw)
            if isinstance(first_msg, dict) and first_msg.get("type") == "auth":
                auth_token = str(first_msg.get("token") or "")
        except Exception:
            await websocket.close(code=4401)
            return

    payload = decode_token(auth_token) if auth_token else None
    if not payload or payload.get("type") != "access" or not payload.get("sub"):
        await websocket.close(code=4401)
        return

    user_id = payload["sub"]
    sid = payload.get("sid")
    if sid and db is not None:
        sess = await db.auth_sessions.find_one({"session_id": sid, "user_id": user_id})
        if not sess or sess.get("is_revoked"):
            await websocket.close(code=4401)
            return

    q = subscribe_user(user_id)
    try:
        await websocket.send_json({"type": "ws.connected", "user_id": user_id})
        while True:
            try:
                evt = await asyncio.wait_for(q.get(), timeout=2.0)
                await websocket.send_json(evt)
            except asyncio.TimeoutError:
                # Check briefly for client ping without blocking
                try:
                    msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
                    if msg == "ping":
                        await websocket.send_json({"type": "pong"})
                except asyncio.TimeoutError:
                    pass
    except WebSocketDisconnect:
        pass
    finally:
        unsubscribe_user(user_id, q)


@router.post("/runs/{run_id}/cancel")
async def cancel_run(
    run_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    run_doc = await db.jarvis_runs.find_one({"run_id": run_id})
    if not run_doc:
        raise not_found("JARVIS Run")
    if run_doc.get("user_id") != current_user["_id"]:
        raise forbidden()

    committed = [s for s in (run_doc.get("step_results") or []) if s.get("status") == "SUCCEEDED"]
    await db.jarvis_runs.update_one(
        {"run_id": run_id, "user_id": current_user["_id"]},
        {"$set": {"status": "CANCELLED", "updated_at": datetime.utcnow()}},
    )
    # Supersede pending approvals for this run
    await db.jarvis_approvals.update_many(
        {"run_id": run_id, "user_id": current_user["_id"], "status": "PENDING_APPROVAL"},
        {"$set": {"status": "CANCELLED", "updated_at": datetime.utcnow()}},
    )
    await emit_run_event(
        run_id=run_id,
        user_id=current_user["_id"],
        event_type="run.cancelled",
        payload={"committed_count": len(committed)},
        db=db,
    )
    return {
        "run_id": run_id,
        "status": "CANCELLED",
        "already_committed_steps": len(committed),
        "message": (
            f"Run cancelled. {len(committed)} already-completed read/UI step(s) remain intact."
            if committed
            else "Run cancelled cleanly with no pending writes executed."
        ),
    }


@router.post("/runs/{run_id}/ui-receipts")
async def submit_ui_receipt(
    run_id: str,
    body: UIReceiptRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    run_doc = await db.jarvis_runs.find_one({"run_id": run_id})
    if not run_doc:
        raise not_found("JARVIS Run")
    if run_doc.get("user_id") != current_user["_id"]:
        raise forbidden()

    await record_redacted_audit(
        user_id=current_user["_id"],
        org_id=None,
        run_id=run_id,
        tool_name=body.tool,
        outcome=f"UI_{body.status}",
        detail=body.detail or body.action_id,
        db=db,
    )
    await emit_run_event(
        run_id=run_id,
        user_id=current_user["_id"],
        event_type="ui.receipt",
        payload=body.model_dump(),
        db=db,
    )
    return {"recorded": True, "action_id": body.action_id, "status": body.status}


# ── Approvals ─────────────────────────────────────────────────────────────────

@router.get("/approvals")
async def get_approvals(
    include_history: bool = False,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await list_pending_approvals(current_user["_id"], db, include_history=include_history)


@router.post("/approvals/{approval_id}/decision")
async def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    claimed, effective_args = await claim_approval_decision(
        user_id=current_user["_id"],
        approval_id=approval_id,
        decision=body.decision,
        note=body.note,
        edited_arguments=body.edited_arguments,
        db=db,
        expected_version=body.expected_version,
        expected_digest=body.expected_digest,
    )

    if body.decision == "REJECT":
        await emit_run_event(
            run_id=claimed["run_id"],
            user_id=current_user["_id"],
            event_type="approval.resolved",
            step_id=claimed["step_id"],
            payload={"approval_id": approval_id, "decision": "REJECT"},
            db=db,
        )
        return {"approval": claimed, "executed": False, "result": None}

    await emit_run_event(
        run_id=claimed["run_id"], user_id=current_user["_id"],
        event_type="approval.executing", step_id=claimed["step_id"],
        payload={"approval_id": approval_id}, db=db,
    )
    exec_result = await execute_approved_proposal(
        claimed_proposal=claimed,
        effective_args=effective_args,
        user=current_user,
        db=db,
    )
    return {"approval": claimed, "executed": True, "result": exec_result}


# ── Capabilities & Preferences ────────────────────────────────────────────────

@router.get("/capabilities")
async def get_capabilities(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await build_capabilities_manifest(current_user, db)


@router.get("/preferences")
async def read_preferences(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await get_user_preferences(current_user["_id"], db)


@router.put("/preferences")
async def update_preferences(
    body: PreferencesRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await upsert_user_preferences(current_user["_id"], body, db)


# ── Threads & Conversation Memory ─────────────────────────────────────────────

@router.get("/threads")
async def list_threads(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    threads = []
    async for doc in db.jarvis_threads.find({"user_id": current_user["_id"]}).sort("updated_at", -1).limit(30):
        doc["id"] = str(doc.pop("_id"))
        threads.append(doc)
    return threads


@router.post("/threads")
async def create_thread(
    body: ThreadCreateRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await get_or_create_thread(current_user["_id"], None, db, title_hint=body.title)


@router.get("/threads/{thread_id}")
async def get_thread(
    thread_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    if not ObjectId.is_valid(thread_id):
        raise bad_request("Invalid thread ID")
    doc = await db.jarvis_threads.find_one({"_id": ObjectId(thread_id)})
    if not doc:
        raise not_found("Thread")
    if doc.get("user_id") != current_user["_id"]:
        raise forbidden()
    doc["id"] = str(doc.pop("_id"))

    messages = []
    async for msg in db.jarvis_messages.find({"thread_id": thread_id, "user_id": current_user["_id"]}).sort("created_at", 1).limit(100):
        msg["id"] = str(msg.pop("_id"))
        messages.append(msg)
    doc["messages"] = messages
    return doc


@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    if not ObjectId.is_valid(thread_id):
        raise bad_request("Invalid thread ID")
    doc = await db.jarvis_threads.find_one({"_id": ObjectId(thread_id)})
    if not doc:
        raise not_found("Thread")
    if doc.get("user_id") != current_user["_id"]:
        raise forbidden()

    await db.jarvis_messages.delete_many({"thread_id": thread_id, "user_id": current_user["_id"]})
    await db.jarvis_threads.delete_one({"_id": ObjectId(thread_id), "user_id": current_user["_id"]})
    return {"deleted": True, "thread_id": thread_id}


# ── Proactive Alerts & Rules ──────────────────────────────────────────────────

@router.get("/alerts")
async def list_alerts(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    rules = []
    async for doc in db.jarvis_alert_rules.find({"user_id": current_user["_id"]}).sort("created_at", -1).limit(50):
        doc["id"] = str(doc.pop("_id"))
        rules.append(doc)
    return rules


@router.post("/alerts")
async def post_alert_rule(
    body: AlertRuleRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await create_alert_rule(current_user["_id"], body, db)


@router.patch("/alerts/{alert_id}")
async def update_alert_rule(
    alert_id: str,
    body: AlertPatchRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await patch_alert_rule(current_user["_id"], alert_id, body, db)


@router.delete("/alerts/{alert_id}")
async def remove_alert_rule(
    alert_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await delete_alert_rule(current_user["_id"], alert_id, db)


@router.get("/proactive")
async def get_proactive_feed(
    org_id: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await collect_proactive_insights(current_user["_id"], db, org_id=org_id)


# ── Voice Provider Session ────────────────────────────────────────────────────

@router.post("/voice/session")
async def create_voice_session(
    provider: str = Query("browser", pattern="^(browser|gemini|openai_realtime)$"),
    current_user: dict = Depends(get_current_user),
):
    return await issue_voice_session_info(provider)


# ── Optional Windows Desktop Companion Pairing ────────────────────────────────

@router.post("/devices/pair/start")
async def start_device_pairing(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    code = secrets.token_hex(4).upper()
    now = datetime.utcnow()
    await db.jarvis_device_pairings.insert_one({
        "user_id": current_user["_id"],
        "code_hash": hashlib.sha256(code.encode()).hexdigest(),
        "used": False,
        "expires_at": now + timedelta(minutes=5),
        "created_at": now,
    })
    return {"pairing_code": code, "expires_in_seconds": 300}


@router.post("/devices/pair/complete")
async def complete_device_pairing(
    body: DevicePairCompleteRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    chash = hashlib.sha256(body.pairing_code.strip().upper().encode()).hexdigest()
    claimed = await db.jarvis_device_pairings.find_one_and_update(
        {"user_id": current_user["_id"], "code_hash": chash, "used": False, "expires_at": {"$gt": now}},
        {"$set": {"used": True, "used_at": now}},
        return_document=True,
    )
    if not claimed:
        raise bad_request("Invalid or expired pairing code")

    allowed = [c for c in body.allowed_capabilities if c in ("desktop.open_app", "desktop.system_stats")]
    device_secret = secrets.token_urlsafe(24)
    doc = {
        "user_id": current_user["_id"],
        "device_name": body.device_name,
        "platform": body.platform,
        "allowed_capabilities": allowed,
        "secret_hash": hashlib.sha256(device_secret.encode()).hexdigest(),
        "status": "PAIRED",
        "last_seen_at": now,
        "created_at": now,
    }
    res = await db.jarvis_devices.insert_one(doc)
    return {
        "device_id": str(res.inserted_id),
        "device_name": body.device_name,
        "device_token": device_secret,
        "allowed_capabilities": allowed,
    }


@router.get("/devices")
async def list_paired_devices(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    devices = []
    async for doc in db.jarvis_devices.find({"user_id": current_user["_id"], "status": "PAIRED"}):
        doc["id"] = str(doc.pop("_id"))
        doc.pop("secret_hash", None)
        devices.append(doc)
    return devices


@router.delete("/devices/{device_id}")
async def revoke_device(
    device_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    if not ObjectId.is_valid(device_id):
        raise bad_request("Invalid device ID")
    res = await db.jarvis_devices.update_one(
        {"_id": ObjectId(device_id), "user_id": current_user["_id"]},
        {"$set": {"status": "REVOKED", "revoked_at": datetime.utcnow()}},
    )
    if res.matched_count == 0:
        raise not_found("Paired device")
    return {"revoked": True, "device_id": device_id}


async def _authenticate_device(device_id: str, x_device_token: Optional[str], db) -> dict:
    if not ObjectId.is_valid(device_id) or not x_device_token:
        raise forbidden()
    dev = await db.jarvis_devices.find_one({"_id": ObjectId(device_id)})
    if not dev or dev.get("status") != "PAIRED":
        raise forbidden()
    expected = dev.get("secret_hash")
    actual = hashlib.sha256(x_device_token.encode()).hexdigest()
    if not secrets.compare_digest(str(expected or ""), actual):
        raise forbidden()
    return dev


@router.post("/devices/{device_id}/heartbeat")
async def device_heartbeat(
    device_id: str,
    x_device_token: Optional[str] = Header(default=None),
    db=Depends(get_db),
):
    dev = await _authenticate_device(device_id, x_device_token, db)
    now = datetime.utcnow()
    await db.jarvis_devices.update_one(
        {"_id": dev["_id"]},
        {"$set": {"last_seen_at": now}},
    )
    return {"alive": True, "device_id": device_id, "server_time": now.isoformat() + "Z"}


@router.get("/devices/{device_id}/commands/next")
async def poll_next_device_command(
    device_id: str,
    x_device_token: Optional[str] = Header(default=None),
    db=Depends(get_db),
):
    dev = await _authenticate_device(device_id, x_device_token, db)
    now = datetime.utcnow()
    # Expire old unclaimed jobs cleanly
    await db.jarvis_desktop_jobs.update_many(
        {"device_id": device_id, "status": "QUEUED", "expires_at": {"$lt": now}},
        {"$set": {"status": "EXPIRED"}},
    )
    claimed = await db.jarvis_desktop_jobs.find_one_and_update(
        {
            "device_id": device_id,
            "user_id": dev["user_id"],
            "status": "QUEUED",
            "expires_at": {"$gte": now},
            "capability": {"$in": dev.get("allowed_capabilities") or []},
        },
        {"$set": {"status": "CLAIMED", "claimed_at": now}},
        return_document=True,
    )
    if not claimed:
        return {"job": None}
    claimed.pop("_id", None)
    return {"job": claimed}


@router.post("/devices/{device_id}/commands/{job_id}/result")
async def post_device_command_result(
    device_id: str,
    job_id: str,
    body: DesktopJobResultRequest,
    x_device_token: Optional[str] = Header(default=None),
    db=Depends(get_db),
):
    dev = await _authenticate_device(device_id, x_device_token, db)
    status_val = body.status
    now = datetime.utcnow()
    updated = await db.jarvis_desktop_jobs.find_one_and_update(
        {"job_id": job_id, "device_id": device_id, "user_id": dev["user_id"], "status": "CLAIMED"},
        {
            "$set": {
                "status": status_val,
                "completed_at": now,
                "result": body.output,
                "error": body.error,
            }
        },
        return_document=True,
    )
    if not updated:
        raise not_found("Claimed desktop job")
    await record_redacted_audit(
        user_id=dev["user_id"],
        org_id=None,
        run_id=job_id,
        tool_name=updated["capability"],
        outcome=status_val,
        detail=str(body.error or body.output or status_val)[:300],
        db=db,
    )
    return {"recorded": True, "job_id": job_id, "status": status_val}
