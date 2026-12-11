from fastapi import APIRouter, Body, Depends, Request, Response, Cookie
from typing import Optional
from app.auth.schemas import (
    RegisterRequest,
    LoginRequest,
    UpdateProfileRequest,
    AuthResponse,
    UserResponse,
    RefreshTokenRequest,
    SessionResponse,
)
from app.auth import service
from app.auth.dependencies import get_current_user
from app.config import settings
from app.utils.exceptions import unauthorized, bad_request, not_found
from app.utils.security import decode_token

router = APIRouter(prefix="/auth", tags=["Authentication"])

COOKIE_SETTINGS = {
    "httponly": True,
    "samesite": "none" if settings.ENVIRONMENT == "production" else "lax",
    "secure": settings.ENVIRONMENT == "production",
}


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/register")
@router.post("/register/")
async def register(req_body: RegisterRequest, request: Request, response: Response):
    user = await service.register_user(
        email=req_body.email,
        password=req_body.password,
        full_name=req_body.full_name,
        account_type=req_body.account_type,
    )
    user_id = str(user["_id"])
    access_token, refresh_token, session_id = await service.create_auth_session(
        user_id,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )

    response.set_cookie("access_token", access_token, max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, **COOKIE_SETTINGS)
    response.set_cookie("refresh_token", refresh_token, max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400, **COOKIE_SETTINGS)

    return AuthResponse(
        user=UserResponse(
            id=user_id,
            email=user["email"],
            full_name=user["full_name"],
            account_type=user["account_type"],
            created_at=user["created_at"],
        ),
        message="Account created successfully",
        access_token=access_token,
        refresh_token=refresh_token,
        session_id=session_id,
    )


@router.post("/login")
@router.post("/login/")
async def login(req_body: LoginRequest, request: Request, response: Response):
    ip_address = _client_ip(request)
    service.check_login_throttle(req_body.email, ip_address)

    user = await service.authenticate_user(req_body.email, req_body.password)
    if not user:
        service.record_failed_login(req_body.email, ip_address)
        raise bad_request("Invalid email or password")

    service.clear_login_throttle(req_body.email, ip_address)
    user_id = str(user["_id"])
    access_token, refresh_token, session_id = await service.create_auth_session(
        user_id,
        user_agent=request.headers.get("User-Agent"),
        ip_address=ip_address,
    )

    response.set_cookie("access_token", access_token, max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, **COOKIE_SETTINGS)
    response.set_cookie("refresh_token", refresh_token, max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400, **COOKIE_SETTINGS)

    return AuthResponse(
        user=UserResponse(
            id=user_id,
            email=user["email"],
            full_name=user["full_name"],
            account_type=user["account_type"],
            created_at=user["created_at"],
        ),
        message="Login successful",
        access_token=access_token,
        refresh_token=refresh_token,
        session_id=session_id,
    )


@router.post("/logout")
@router.post("/logout/")
async def logout(
    request: Request,
    response: Response,
    access_token: Optional[str] = Cookie(default=None),
    refresh_token: Optional[str] = Cookie(default=None),
):
    token = (
        request.headers.get("X-Access-Token")
        or (request.headers.get("Authorization", "")[7:] if request.headers.get("Authorization", "").startswith("Bearer ") else None)
        or access_token
        or refresh_token
    )
    if token:
        payload = decode_token(token)
        if payload and payload.get("sid"):
            await service.revoke_session(payload["sid"], payload.get("sub"))

    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    return {"message": "Logged out successfully"}


@router.post("/refresh")
@router.post("/refresh/")
async def refresh_token(
    request: Request,
    response: Response,
    body: Optional[RefreshTokenRequest] = Body(default=None),
    refresh_token: Optional[str] = Cookie(default=None),
):
    token = (
        (body.refresh_token if body else None)
        or request.headers.get("X-Refresh-Token")
        or refresh_token
    )
    if not token:
        raise unauthorized("Refresh token missing")
    payload = decode_token(token)
    if not payload or payload.get("type") != "refresh":
        raise unauthorized("Invalid refresh token")

    user_id = payload.get("sub")
    user = await service.get_user_by_id(user_id)
    if not user or not user.get("is_active"):
        raise unauthorized()

    new_access_token, new_refresh_token, session_id = await service.rotate_refresh_session(
        refresh_token=token,
        user_id=user_id,
        session_id=payload.get("sid"),
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    response.set_cookie("access_token", new_access_token, max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, **COOKIE_SETTINGS)
    response.set_cookie("refresh_token", new_refresh_token, max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400, **COOKIE_SETTINGS)
    return {
        "message": "Token refreshed",
        "access_token": new_access_token,
        "refresh_token": new_refresh_token,
        "session_id": session_id,
    }


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(current_user: dict = Depends(get_current_user)):
    return await service.list_user_sessions(
        current_user["_id"],
        current_session_id=current_user.get("_session_id"),
    )


@router.delete("/sessions/{session_id}")
async def revoke_single_session(
    session_id: str,
    current_user: dict = Depends(get_current_user),
):
    revoked = await service.revoke_session(session_id, current_user["_id"])
    if not revoked:
        raise not_found("Session")
    return {"message": "Session revoked", "session_id": session_id}


@router.post("/logout-all")
async def logout_all_sessions(
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    count = await service.revoke_all_user_sessions(current_user["_id"])
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    return {"message": "All sessions revoked", "revoked_count": count}


@router.get("/me")
@router.get("/me/")
async def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(
        id=current_user["_id"],
        email=current_user["email"],
        full_name=current_user["full_name"],
        account_type=current_user["account_type"],
        created_at=current_user["created_at"],
    )


@router.put("/me")
@router.put("/me/")
async def update_me(
    request: UpdateProfileRequest,
    current_user: dict = Depends(get_current_user),
):
    from app.database import get_db
    from datetime import datetime
    db = get_db()
    updates = request.model_dump(exclude_none=True)

    if "full_name" in updates:
        await db.users.update_one(
            {"_id": __import__("bson").ObjectId(current_user["_id"])},
            {"$set": {"full_name": updates["full_name"], "updated_at": datetime.utcnow()}},
        )

    profile_updates = {k: v for k, v in updates.items() if k != "full_name"}
    if profile_updates:
        profile_updates["updated_at"] = datetime.utcnow()
        await db.profiles.update_one(
            {"user_id": current_user["_id"]},
            {"$set": profile_updates},
            upsert=True,
        )

    return {"message": "Profile updated successfully"}
