"""Optional short-lived voice provider session endpoint helper."""
import os
import uuid
from typing import Any
from app.config import settings


def issue_voice_session_info(provider: str = "browser") -> dict[str, Any]:
    if provider == "openai_realtime":
        has_key = bool(os.getenv("OPENAI_REALTIME_API_KEY") or (settings.LLM_PROVIDER == "openai" and settings.LLM_API_KEY))
        if not has_key:
            return {
                "provider": "openai_realtime",
                "status": "UNCONFIGURED",
                "fallback": "browser",
                "message": "Realtime voice key is not configured on backend; falling back to browser Speech API / text mode.",
            }
        # Never return raw long-lived API key to client
        return {
            "provider": "openai_realtime",
            "status": "AVAILABLE",
            "ephemeral_session_id": f"rt_{uuid.uuid4().hex[:16]}",
            "expires_in_seconds": 300,
        }

    return {
        "provider": "browser",
        "status": "AVAILABLE",
        "session_id": f"vs_{uuid.uuid4().hex[:12]}",
        "privacy_notice": "Browser Web Speech Recognition may process utterances through browser speech services when mic is armed.",
    }
