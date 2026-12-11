"""
JARVIS Monotonic Event Stream Bus (MongoDB-backed + asyncio subscriber queues).
Supports live SSE / WebSocket delivery AND cursor-based replay (`since_seq`).
"""
import asyncio
from datetime import datetime
from typing import Any, Optional


_RUN_SUBSCRIBERS: dict[str, set[asyncio.Queue]] = {}
_USER_SUBSCRIBERS: dict[str, set[asyncio.Queue]] = {}


def subscribe_run(run_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _RUN_SUBSCRIBERS.setdefault(run_id, set()).add(q)
    return q


def unsubscribe_run(run_id: str, q: asyncio.Queue) -> None:
    subs = _RUN_SUBSCRIBERS.get(run_id)
    if subs:
        subs.discard(q)
        if not subs:
            _RUN_SUBSCRIBERS.pop(run_id, None)


def subscribe_user(user_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _USER_SUBSCRIBERS.setdefault(user_id, set()).add(q)
    return q


def unsubscribe_user(user_id: str, q: asyncio.Queue) -> None:
    subs = _USER_SUBSCRIBERS.get(user_id)
    if subs:
        subs.discard(q)
        if not subs:
            _USER_SUBSCRIBERS.pop(user_id, None)


async def emit_run_event(
    *,
    run_id: str,
    user_id: str,
    event_type: str,
    payload: dict[str, Any],
    db,
    step_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    Persist an immutable sequenced event for `run_id` and push to live SSE/WS subscribers.
    """
    now = datetime.utcnow()
    # Compute monotonic seq atomically via counters collection
    counter_doc = await db.jarvis_event_counters.find_one_and_update(
        {"_id": run_id},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=True,
    )
    seq = int((counter_doc or {}).get("seq", 1))

    event = {
        "version": 1,
        "run_id": run_id,
        "user_id": user_id,
        "seq": seq,
        "type": event_type,
        "timestamp": now.isoformat() + "Z",
        "step_id": step_id,
        "payload": payload,
        "created_at": now,
    }
    await db.jarvis_events.insert_one(dict(event))
    event.pop("created_at", None)

    for q in list(_RUN_SUBSCRIBERS.get(run_id, ())):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            pass
    for q in list(_USER_SUBSCRIBERS.get(user_id, ())):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            pass

    return event


async def emit_user_alert(user_id: str, alert_payload: dict[str, Any]) -> None:
    """Push a background proactive worker alert to active user SSE/WS subscribers."""
    event = {
        "version": 1,
        "type": "alert.triggered",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "payload": alert_payload,
    }
    for q in list(_USER_SUBSCRIBERS.get(user_id, ())):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            pass


async def replay_run_events(run_id: str, user_id: str, since_seq: int, db) -> list[dict[str, Any]]:
    cursor = db.jarvis_events.find(
        {"run_id": run_id, "user_id": user_id, "seq": {"$gt": since_seq}}
    ).sort("seq", 1).limit(500)
    items = []
    async for doc in cursor:
        doc.pop("_id", None)
        doc.pop("created_at", None)
        items.append(doc)
    return items
