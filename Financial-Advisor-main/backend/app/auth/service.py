from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional
import uuid
from bson import ObjectId
from fastapi import HTTPException
from app.config import settings
from app.database import get_db
from app.utils.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    hash_token,
)
from app.utils.exceptions import bad_request, unauthorized, conflict


# Sliding-window in-memory login throttle (per email + IP)
_FAILED_LOGINS: dict[str, list[datetime]] = defaultdict(list)
_LOGIN_WINDOW = timedelta(minutes=10)
_MAX_FAILED_ATTEMPTS = 5


def _throttle_key(email: str, ip_address: Optional[str]) -> str:
    return f"{email.lower().strip()}:{ip_address or 'unknown'}"


def check_login_throttle(email: str, ip_address: Optional[str] = None) -> None:
    now = datetime.utcnow()
    key = _throttle_key(email, ip_address)
    recent = [ts for ts in _FAILED_LOGINS.get(key, []) if now - ts < _LOGIN_WINDOW]
    if recent:
        _FAILED_LOGINS[key] = recent
    else:
        _FAILED_LOGINS.pop(key, None)
    if len(recent) >= _MAX_FAILED_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Please wait 10 minutes before trying again.",
        )


def record_failed_login(email: str, ip_address: Optional[str] = None) -> None:
    now = datetime.utcnow()
    key = _throttle_key(email, ip_address)
    _FAILED_LOGINS[key] = [
        ts for ts in _FAILED_LOGINS[key] if now - ts < _LOGIN_WINDOW
    ] + [now]


def clear_login_throttle(email: str, ip_address: Optional[str] = None) -> None:
    _FAILED_LOGINS.pop(_throttle_key(email, ip_address), None)


async def register_user(email: str, password: str, full_name: str, account_type: str) -> dict:
    db = get_db()
    # Check duplicate email
    existing = await db.users.find_one({"email": email.lower()})
    if existing:
        raise conflict("An account with this email already exists")

    now = datetime.utcnow()
    user_doc = {
        "email": email.lower(),
        "password_hash": hash_password(password),
        "full_name": full_name,
        "account_type": account_type,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    result = await db.users.insert_one(user_doc)
    user_id = str(result.inserted_id)

    # Create default profile
    await db.profiles.insert_one({
        "user_id": user_id,
        "risk_profile": "MODERATE",
        "currency": "INR",
        "created_at": now,
        "updated_at": now,
    })

    return {**user_doc, "_id": user_id}


async def authenticate_user(email: str, password: str) -> Optional[dict]:
    db = get_db()
    user = await db.users.find_one({"email": email.lower()})
    if not user:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    if not user.get("is_active"):
        return None
    user["_id"] = str(user["_id"])
    return user


async def get_user_by_id(user_id: str) -> Optional[dict]:
    db = get_db()
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        if user:
            user["_id"] = str(user["_id"])
        return user
    except Exception:
        return None


def generate_tokens(user_id: str, session_id: Optional[str] = None) -> tuple[str, str]:
    data = {"sub": user_id}
    if session_id:
        data["sid"] = session_id
    return create_access_token(data), create_refresh_token(data)


async def create_auth_session(
    user_id: str,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> tuple[str, str, str]:
    """Issue session-bound access & refresh tokens and persist session metadata."""
    db = get_db()
    session_id = uuid.uuid4().hex
    access_token, refresh_token = generate_tokens(user_id, session_id=session_id)
    now = datetime.utcnow()
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    await db.auth_sessions.insert_one({
        "session_id": session_id,
        "user_id": user_id,
        "user_agent": (user_agent or "")[:240] or "Unknown Client",
        "ip_address": ip_address or "unknown",
        "refresh_token_hash": hash_token(refresh_token),
        "is_revoked": False,
        "created_at": now,
        "last_used_at": now,
        "expires_at": expires_at,
    })
    return access_token, refresh_token, session_id


async def rotate_refresh_session(
    refresh_token: str,
    user_id: str,
    session_id: Optional[str],
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> tuple[str, str, Optional[str]]:
    """
    Validate and rotate refresh token for a session.
    Detects refresh-token reuse and revokes compromised sessions.
    """
    db = get_db()
    if not session_id:
        # Legacy refresh token without sid -> issue a fresh tracked session
        return await create_auth_session(user_id, user_agent=user_agent, ip_address=ip_address)

    session = await db.auth_sessions.find_one({"session_id": session_id, "user_id": user_id})
    if not session or session.get("is_revoked"):
        raise unauthorized("Session has been revoked")

    if session.get("expires_at") and session["expires_at"] < datetime.utcnow():
        await db.auth_sessions.update_one(
            {"session_id": session_id},
            {"$set": {"is_revoked": True, "revoked_at": datetime.utcnow()}},
        )
        raise unauthorized("Session has expired")

    presented_hash = hash_token(refresh_token)
    if session.get("refresh_token_hash") != presented_hash:
        # Refresh token reuse detected — revoke session immediately
        await db.auth_sessions.update_one(
            {"session_id": session_id},
            {"$set": {"is_revoked": True, "revoked_at": datetime.utcnow(), "revocation_reason": "token_reuse"}},
        )
        raise unauthorized("Refresh token reuse detected; session revoked")

    new_access, new_refresh = generate_tokens(user_id, session_id=session_id)
    now = datetime.utcnow()
    await db.auth_sessions.update_one(
        {"session_id": session_id},
        {
            "$set": {
                "refresh_token_hash": hash_token(new_refresh),
                "last_used_at": now,
                "expires_at": now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
                **({"user_agent": user_agent[:240]} if user_agent else {}),
                **({"ip_address": ip_address} if ip_address else {}),
            }
        },
    )
    return new_access, new_refresh, session_id


async def revoke_session(session_id: str, user_id: Optional[str] = None) -> bool:
    db = get_db()
    query = {"session_id": session_id}
    if user_id:
        query["user_id"] = user_id
    res = await db.auth_sessions.update_one(
        query,
        {"$set": {"is_revoked": True, "revoked_at": datetime.utcnow()}},
    )
    return res.matched_count > 0


async def revoke_all_user_sessions(user_id: str) -> int:
    db = get_db()
    res = await db.auth_sessions.update_many(
        {"user_id": user_id, "is_revoked": False},
        {"$set": {"is_revoked": True, "revoked_at": datetime.utcnow()}},
    )
    return res.modified_count


async def list_user_sessions(user_id: str, current_session_id: Optional[str] = None) -> list[dict]:
    db = get_db()
    cursor = db.auth_sessions.find({"user_id": user_id}).sort("last_used_at", -1).limit(30)
    sessions = []
    async for doc in cursor:
        sessions.append({
            "session_id": doc["session_id"],
            "user_agent": doc.get("user_agent"),
            "ip_address": doc.get("ip_address"),
            "created_at": doc["created_at"],
            "last_used_at": doc.get("last_used_at"),
            "expires_at": doc["expires_at"],
            "is_current": bool(current_session_id and doc["session_id"] == current_session_id),
            "is_revoked": bool(doc.get("is_revoked", False)),
        })
    return sessions
