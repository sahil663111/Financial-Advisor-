"""
Security & allowlist guardrails for the optional JARVIS Windows Desktop Companion.
Never exposes arbitrary shell execution, raw file scanning, or credential access.
"""
import hashlib
import hmac
from pathlib import Path
from typing import Any


ALLOWLISTED_APPS: dict[str, list[str]] = {
    "calculator": ["calc.exe"],
    "notepad": ["notepad.exe"],
    "financial_os_browser": ["cmd_open_https_only"],  # handled cleanly via webbrowser.open on HTTPS URL
}


def validate_app_launch(app_id: str) -> list[str]:
    if app_id not in ALLOWLISTED_APPS:
        raise PermissionError(f"Application '{app_id}' is not in the allowlisted desktop catalog.")
    return ALLOWLISTED_APPS[app_id]


def resolve_safe_user_path(candidate_path: str, allowed_roots: list[Path]) -> Path:
    """
    Canonicalize path and enforce strict containment inside explicitly user-selected roots.
    Rejects directory traversal (`..`) and symlink escapes.
    """
    if not allowed_roots:
        raise PermissionError("No user-authorized roots configured for file search.")
    resolved_target = Path(candidate_path).resolve(strict=False)
    for root in allowed_roots:
        resolved_root = root.resolve(strict=False)
        try:
            resolved_target.relative_to(resolved_root)
            return resolved_target
        except ValueError:
            continue
    raise PermissionError(f"Path '{candidate_path}' escapes user-selected roots.")


def verify_bridge_token(provided: str, expected_secret_hash: str) -> bool:
    if not provided or not expected_secret_hash:
        return False
    digest = hashlib.sha256(provided.encode("utf-8")).hexdigest()
    return hmac.compare_digest(digest, expected_secret_hash)


def filter_allowed_origin(origin: str | None) -> bool:
    if not origin:
        return False
    allowed = {"http://localhost:3000", "http://127.0.0.1:3000"}
    return origin.rstrip("/") in allowed
