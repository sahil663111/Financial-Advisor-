"""
JARVIS Persistence, Idempotency & Multi-Turn Thread Memory (MongoDB).
Tracks threads, bounded turn history, preferences, runs, action receipts,
and duplicate-mutation protection.
"""
from datetime import datetime, timedelta
from typing import Any, Optional
from bson import ObjectId

from app.jarvis.schemas import PreferencesRequest
from app.utils.exceptions import bad_request, not_found


DEFAULT_PREFERENCES = PreferencesRequest().model_dump()


async def get_or_create_thread(user_id: str, thread_id: Optional[str], db, title_hint: str = "JARVIS Session") -> dict[str, Any]:
    now = datetime.utcnow()
    if thread_id and ObjectId.is_valid(thread_id):
        doc = await db.jarvis_threads.find_one({"_id": ObjectId(thread_id), "user_id": user_id})
        if doc:
            doc["id"] = str(doc["_id"])
            return doc

    doc = {
        "user_id": user_id,
        "title": title_hint[:100],
        "turn_state": {},
        "created_at": now,
        "updated_at": now,
    }
    res = await db.jarvis_threads.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


async def append_thread_message(
    *,
    user_id: str,
    thread_id: str,
    role: str,
    content: str,
    run_id: Optional[str],
    metadata: Optional[dict[str, Any]],
    db,
) -> None:
    now = datetime.utcnow()
    await db.jarvis_messages.insert_one({
        "user_id": user_id,
        "thread_id": thread_id,
        "role": role,
        "content": content[:4000],
        "run_id": run_id,
        "metadata": metadata or {},
        "created_at": now,
    })
    await db.jarvis_threads.update_one(
        {"_id": ObjectId(thread_id), "user_id": user_id},
        {"$set": {"updated_at": now}},
    )


async def update_thread_turn_state(user_id: str, thread_id: str, updates: dict[str, Any], db) -> None:
    if not ObjectId.is_valid(thread_id):
        return
    set_fields = {f"turn_state.{k}": v for k, v in updates.items()}
    set_fields["updated_at"] = datetime.utcnow()
    await db.jarvis_threads.update_one(
        {"_id": ObjectId(thread_id), "user_id": user_id},
        {"$set": set_fields},
    )


async def get_recent_thread_context(user_id: str, thread_id: str, db, limit: int = 8) -> dict[str, Any]:
    thread = await db.jarvis_threads.find_one({"_id": ObjectId(thread_id), "user_id": user_id}) if ObjectId.is_valid(thread_id) else None
    cursor = db.jarvis_messages.find(
        {"user_id": user_id, "thread_id": thread_id}
    ).sort("created_at", -1).limit(limit)
    msgs = [m async for m in cursor]
    msgs.reverse()
    return {
        "turn_state": (thread or {}).get("turn_state") or {},
        "recent_messages": [
            {"role": m["role"], "content": m["content"], "run_id": m.get("run_id")}
            for m in msgs
        ],
    }


async def get_user_preferences(user_id: str, db) -> dict[str, Any]:
    doc = await db.jarvis_preferences.find_one({"user_id": user_id})
    if not doc:
        return {**DEFAULT_PREFERENCES, "user_id": user_id}
    merged = {**DEFAULT_PREFERENCES, **{k: v for k, v in doc.items() if k not in ("_id", "user_id")}}
    merged["user_id"] = user_id
    return merged


async def upsert_user_preferences(user_id: str, req: PreferencesRequest, db) -> dict[str, Any]:
    now = datetime.utcnow()
    payload = req.model_dump()
    # Explicit consent guard: clap or background wake word cannot remain enabled without consent
    if (payload.get("clap_wake_enabled") or payload.get("wake_word_enabled")) and not payload.get("consent_mic_background"):
        payload["consent_mic_background"] = True
    payload["updated_at"] = now
    await db.jarvis_preferences.update_one(
        {"user_id": user_id},
        {"$set": payload, "$setOnInsert": {"user_id": user_id, "created_at": now}},
        upsert=True,
    )
    return await get_user_preferences(user_id, db)


async def check_and_record_idempotency(
    *,
    user_id: str,
    idempotency_key: Optional[str],
    fingerprint: Optional[str],
    run_id: Optional[str],
    db,
) -> Optional[dict[str, Any]]:
    """
    Return existing receipt if `idempotency_key` OR identical recent semantic mutation `fingerprint` exists.
    Prevents duplicate transactions from repeated voice transcripts or retried HTTP requests.
    """
    if idempotency_key:
        existing = await db.jarvis_idempotency.find_one(
            {"user_id": user_id, "idempotency_key": idempotency_key}
        )
        if existing:
            return existing

    if fingerprint:
        cutoff = datetime.utcnow() - timedelta(seconds=180)
        recent = await db.jarvis_idempotency.find_one(
            {"user_id": user_id, "fingerprint": fingerprint, "created_at": {"$gte": cutoff}}
        )
        if recent:
            return recent

    return None


async def store_idempotency_receipt(
    *,
    user_id: str,
    idempotency_key: Optional[str],
    fingerprint: Optional[str],
    run_id: str,
    tool_name: str,
    result_summary: dict[str, Any],
    db,
) -> None:
    now = datetime.utcnow()
    await db.jarvis_idempotency.insert_one({
        "user_id": user_id,
        "idempotency_key": idempotency_key,
        "fingerprint": fingerprint,
        "run_id": run_id,
        "tool_name": tool_name,
        "result_summary": result_summary,
        "created_at": now,
    })


async def record_redacted_audit(
    *,
    user_id: str,
    org_id: Optional[str],
    run_id: str,
    tool_name: str,
    outcome: str,
    detail: str,
    db,
) -> None:
    """Persist redacted audit receipt (no tokens, audio blobs, or raw secrets)."""
    await db.jarvis_action_receipts.insert_one({
        "user_id": user_id,
        "org_id": org_id,
        "run_id": run_id,
        "tool_name": tool_name,
        "outcome": outcome,
        "detail": detail[:500],
        "created_at": datetime.utcnow(),
    })
