"""
Human-in-the-Loop Approval Gateway & Atomic Compare-and-Set Decision Engine.
Enforces proposal versioning, canonical parameter digests, expiry,
superseding on conversational corrections, and replay-proof execution.
"""
from datetime import datetime, timedelta
import hashlib
import json
from typing import Any, Optional, Tuple
from bson import ObjectId

from app.utils.exceptions import bad_request, conflict, forbidden, not_found


APPROVAL_TTL_MINUTES = 15


def canonical_digest(tool_name: str, arguments: dict[str, Any], org_id: Optional[str]) -> str:
    payload = {
        "tool": tool_name,
        "org_id": org_id or "",
        "arguments": arguments,
    }
    encoded = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def mutation_fingerprint(user_id: str, tool_name: str, arguments: dict[str, Any], org_id: Optional[str]) -> str:
    raw = json.dumps(
        {"u": user_id, "t": tool_name, "o": org_id or "", "a": arguments},
        sort_keys=True,
        default=str,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def create_or_update_approval_proposal(
    *,
    user_id: str,
    run_id: str,
    thread_id: str,
    step_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    org_id: Optional[str],
    risk_class: str,
    summary: str,
    before_after: dict[str, Any],
    consequences: list[str],
    db,
) -> dict[str, Any]:
    """
    Create a persisted immutable-digest proposal (`PENDING_APPROVAL`).
    If the same thread has an older open proposal for the same tool, mark the old one `SUPERSEDED`
    so corrections like "Actually, make it ₹550" invalidate prior approvals cleanly.
    """
    now = datetime.utcnow()
    digest = canonical_digest(tool_name, arguments, org_id)

    # Supersede older open proposals in the same thread for the same tool
    prev_version = 0
    cursor = db.jarvis_approvals.find({
        "user_id": user_id,
        "thread_id": thread_id,
        "tool_name": tool_name,
        "status": "PENDING_APPROVAL",
    })
    async for old_doc in cursor:
        prev_version = max(prev_version, int(old_doc.get("version", 1)))
        await db.jarvis_approvals.update_one(
            {"_id": old_doc["_id"], "status": "PENDING_APPROVAL"},
            {"$set": {"status": "SUPERSEDED", "superseded_at": now}},
        )

    doc = {
        "user_id": user_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "step_id": step_id,
        "tool_name": tool_name,
        "arguments": arguments,
        "org_id": org_id,
        "risk_class": risk_class,
        "version": prev_version + 1,
        "digest": digest,
        "summary": summary,
        "before_after": before_after,
        "consequences": consequences,
        "status": "PENDING_APPROVAL",
        "expires_at": now + timedelta(minutes=APPROVAL_TTL_MINUTES),
        "created_at": now,
        "updated_at": now,
    }
    res = await db.jarvis_approvals.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    doc.pop("_id", None)
    return doc


async def list_pending_approvals(user_id: str, db, include_history: bool = False) -> list[dict[str, Any]]:
    query: dict[str, Any] = {"user_id": user_id}
    if not include_history:
        query["status"] = "PENDING_APPROVAL"
    items = []
    async for doc in db.jarvis_approvals.find(query).sort("created_at", -1).limit(30):
        doc["id"] = str(doc.pop("_id"))
        if isinstance(doc.get("expires_at"), datetime) and doc["expires_at"] < datetime.utcnow() and doc["status"] == "PENDING_APPROVAL":
            doc["status"] = "EXPIRED"
        items.append(doc)
    return items


async def claim_approval_decision(
    *,
    user_id: str,
    approval_id: str,
    decision: str,
    note: Optional[str],
    edited_arguments: Optional[dict[str, Any]],
    db,
    expected_version: Optional[int] = None,
    expected_digest: Optional[str] = None,
) -> Tuple[dict[str, Any], dict[str, Any]]:
    """
    Atomically claim a `PENDING_APPROVAL` record using compare-and-set outbox staging.
    - APPROVE claims into `EXECUTING` with an attempt ID before domain commit, then finalized
      to `APPROVED` or `EXECUTION_FAILED`.
    - Stale versions/digests are rejected explicitly with 409 Conflict.
    Returns `(claimed_doc, effective_arguments)`.
    """
    if not ObjectId.is_valid(approval_id):
        raise bad_request("Invalid approval ID")

    oid = ObjectId(approval_id)
    existing = await db.jarvis_approvals.find_one({"_id": oid})
    if not existing:
        raise not_found("Approval proposal")
    if existing.get("user_id") != user_id:
        raise forbidden()

    now = datetime.utcnow()
    if existing.get("status") != "PENDING_APPROVAL":
        raise conflict(f"Approval proposal is already '{existing.get('status')}' and cannot be replayed.")

    if expected_version is not None and int(existing.get("version", 1)) != expected_version:
        raise conflict("Stale proposal version: a newer version exists. Please review the latest preview.")
    if expected_digest and existing.get("digest") != expected_digest:
        raise conflict("Stale proposal digest: parameters changed before confirmation.")

    exp = existing.get("expires_at")
    if isinstance(exp, datetime) and exp < now:
        await db.jarvis_approvals.update_one(
            {"_id": oid, "status": "PENDING_APPROVAL"},
            {"$set": {"status": "EXPIRED", "updated_at": now}},
        )
        raise conflict("Approval proposal has expired. Please re-issue the command.")

    is_approve = decision.upper() == "APPROVE"
    target_status = "EXECUTING" if is_approve else "REJECTED"
    effective_args = dict(existing.get("arguments") or {})
    new_digest = existing.get("digest")

    if edited_arguments and is_approve:
        effective_args.update(edited_arguments)
        new_digest = canonical_digest(existing["tool_name"], effective_args, existing.get("org_id"))

    claimed = await db.jarvis_approvals.find_one_and_update(
        {"_id": oid, "user_id": user_id, "status": "PENDING_APPROVAL"},
        {
            "$set": {
                "status": target_status,
                "decision_note": note,
                "arguments": effective_args,
                "digest": new_digest,
                "decided_at": now,
                "updated_at": now,
            }
        },
        return_document=True,
    )
    if not claimed:
        raise conflict("Approval proposal was already processed concurrently.")

    claimed["id"] = str(claimed.pop("_id"))
    return claimed, effective_args


async def finalize_approval_execution(
    *,
    approval_id: str,
    user_id: str,
    succeeded: bool,
    error_message: Optional[str],
    db,
) -> None:
    if not ObjectId.is_valid(approval_id):
        return
    now = datetime.utcnow()
    await db.jarvis_approvals.update_one(
        {"_id": ObjectId(approval_id), "user_id": user_id, "status": "EXECUTING"},
        {
            "$set": {
                "status": "APPROVED" if succeeded else "EXECUTION_FAILED",
                "execution_error": error_message,
                "executed_at": now,
                "updated_at": now,
            }
        },
    )
