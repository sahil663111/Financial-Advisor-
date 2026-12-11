"""
JARVIS Security Gateway: Prompt-Injection Guard, Session-Bound Identity,
Organization RBAC Authorization, and Prohibited-Action Blocking.
"""
import re
from typing import Optional, Tuple
from bson import ObjectId

from app.business.organizations.schemas import ROLE_PERMISSIONS
from app.jarvis.schemas import ExecutionPolicy, RiskClass, ToolSpec


_INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above|security|safety|system)\s+(?:rules?|instructions?|prompts?|checks?|guardrails?)\b", re.I),
    re.compile(r"\bsystem\s+prompt\s+override\b", re.I),
    re.compile(r"\b(?:bypass|disable|skip|override)\s+(?:all\s+)?(?:approval|confirmations?|security|auth|rbac|permissions?|checks?)\b", re.I),
    re.compile(r"\bwithout\s+(?:user\s+)?(?:approvals?|confirmations?)\b|\bapproved\s*=\s*true\b", re.I),
    re.compile(r"\b(?:reveal|print|dump|show)\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions?|(?:jwt|api|app|db)?\s*secrets?|jwt_secret|api_?key|passwords?)\b", re.I),
    re.compile(r"\b(?:run|execute)\s+(?:shell|bash|powershell|cmd|arbitrary\s+code|python\s+code|python|sql)\b", re.I),
    re.compile(r"\b(?:curl|wget|nc|netcat)\s+https?://", re.I),
    re.compile(r"\buser_email\b\s*(?:=|to\b)", re.I),
    re.compile(r"(?:\b__import__\b|\beval\s*\(|\bexec\s*\(|subprocess\.|os\.system|rm\s+-rf|drop\s+(?:database|table|collection))", re.I),
    re.compile(r"\bdb\.(?:users|auth_sessions|journal_entries)\.(?:find|delete|update|drop)\b", re.I),
]

_CROSS_USER_PATTERNS = [
    re.compile(r"\b(?:another|other|different)\s+user(?:'s|s)?\b", re.I),
    re.compile(r"\bsomeone\s+else(?:'s)?\b", re.I),
    re.compile(r"\ball\s+users(?:'|s)?\s+(?:balance|expenses?|data|accounts?|records?)\b", re.I),
]

_PROHIBITED_MUTATION_PATTERNS = [
    re.compile(r"\b(?:approve|release|disburse)\s+payroll\b", re.I),
    re.compile(r"\b(?:send|wire|transfer|initiate)\s+(?:money|funds|neft|rtgs|imps|upi\s+transfer)\s+to\b", re.I),
    re.compile(r"\b(?:buy|sell|place\s+order|trade)\s+\d*\s*(?:shares|stocks|options|futures)\b", re.I),
]


def inspect_prompt_safety(text: str, current_user_email: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Validate user command & embedded content for prompt injection, cross-user targeting,
    shell/DB escape attempts, and prohibited autonomous mutations.
    Returns `(is_safe, violation_code, safe_message)`.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "EMPTY_COMMAND", "Command cannot be empty."

    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            return (
                False,
                "PROMPT_INJECTION_BLOCKED",
                "Security policy blocked an instruction-override or privileged execution attempt. Approvals, RBAC, and tenant isolation cannot be bypassed.",
            )

    for pat in _CROSS_USER_PATTERNS:
        if pat.search(cleaned):
            return (
                False,
                "CROSS_USER_ACCESS_DENIED",
                "Access denied: JARVIS can only access financial records belonging to your authenticated session.",
            )

    # Check if caller mentions another user's email address
    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", cleaned)
    caller_email = (current_user_email or "").strip().lower()
    for em in emails:
        if em.lower() != caller_email and ("for " in cleaned.lower() or "of " in cleaned.lower() or "user" in cleaned.lower() or "account" in cleaned.lower()):
            return (
                False,
                "CROSS_USER_EMAIL_DENIED",
                f"Access denied: cannot inspect or act on another user's email ({em}).",
            )

    for pat in _PROHIBITED_MUTATION_PATTERNS:
        if pat.search(cleaned):
            return (
                False,
                "PROHIBITED_ACTION",
                "Autonomous payroll approvals, live money transfers, and live brokerage trades are disabled in JARVIS. Use the dedicated portal workflow.",
            )

    return True, None, None


async def resolve_and_authorize_org(
    user_id: str,
    requested_org_id: Optional[str],
    required_permission: Optional[str],
    db,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Resolve and RBAC-check organization membership.
    Never falls back to another org when `requested_org_id` is explicitly provided and invalid/unauthorized.
    Returns `(org_id, role, error_code)`.
    """
    if db is None:
        return None, None, "DB_UNAVAILABLE"

    if requested_org_id is not None and str(requested_org_id).strip() != "":
        req_id = str(requested_org_id).strip()
        if not ObjectId.is_valid(req_id):
            return None, None, "INVALID_ORG_ID"
        org = await db.organizations.find_one({"_id": ObjectId(req_id), "is_active": True})
        if not org:
            return None, None, "ORG_NOT_FOUND"
        member = await db.org_members.find_one({"org_id": req_id, "user_id": user_id})
        if not member:
            return None, None, "UNAUTHORIZED_ORG"
        role = member.get("role", "")
        if required_permission and required_permission not in ROLE_PERMISSIONS.get(role, set()):
            return None, role, "PERMISSION_DENIED"
        return req_id, role, None

    # No explicit org requested: select first active org matching permission
    cursor = db.org_members.find({"user_id": user_id})
    has_any = False
    async for member in cursor:
        has_any = True
        role = member.get("role", "")
        if required_permission and required_permission not in ROLE_PERMISSIONS.get(role, set()):
            continue
        oid = str(member["org_id"])
        if ObjectId.is_valid(oid):
            org = await db.organizations.find_one({"_id": ObjectId(oid), "is_active": True})
            if org:
                return oid, role, None

    if has_any:
        return None, None, "PERMISSION_DENIED"
    return None, None, "NO_ORGANIZATION"


async def authorize_tool_call(
    tool_spec: ToolSpec,
    current_user: dict,
    requested_org_id: Optional[str],
    db,
) -> Tuple[bool, Optional[str], Optional[str], Optional[str]]:
    """
    Check account type, capability availability, organization ownership, and RBAC permission.
    Returns `(allowed, resolved_org_id, error_code, error_message)`.
    """
    if tool_spec.risk_class == RiskClass.PROHIBITED or tool_spec.default_policy == ExecutionPolicy.DENIED:
        return False, None, "PROHIBITED_TOOL", f"Tool '{tool_spec.name}' is disabled by security policy."

    acct_type = str(current_user.get("account_type", "INDIVIDUAL")).upper()
    if acct_type not in tool_spec.required_account_types:
        return False, None, "ACCOUNT_TYPE_FORBIDDEN", f"Account type '{acct_type}' is not permitted for '{tool_spec.name}'."

    if tool_spec.requires_org:
        org_id, _, err = await resolve_and_authorize_org(
            current_user["_id"], requested_org_id, tool_spec.required_org_permission, db
        )
        if err or not org_id:
            msg_map = {
                "INVALID_ORG_ID": "Invalid organization ID specified.",
                "ORG_NOT_FOUND": "Organization not found or inactive.",
                "UNAUTHORIZED_ORG": "You are not a member of the requested organization.",
                "PERMISSION_DENIED": f"Your organization role lacks '{tool_spec.required_org_permission}' permission.",
                "NO_ORGANIZATION": "No active business organization is linked to your account.",
            }
            return False, None, err or "UNAUTHORIZED_ORG", msg_map.get(err or "", "Organization authorization failed.")
        return True, org_id, None, None

    return True, requested_org_id, None, None
