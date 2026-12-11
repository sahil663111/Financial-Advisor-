"""
Voice Provider Session Issuance Helper.
Integrates cleanly with OpenAI Realtime ephemeral client-secret minting when
OPENAI_REALTIME_API_KEY is configured, or degrades honestly to browser Speech/TTS/text.
Never generates fake local realtime tokens or exposes long-lived backend API keys.
"""
import os
import uuid
from typing import Any
import httpx

from app.config import settings


async def issue_voice_session_info(provider: str = "browser") -> dict[str, Any]:
    if provider == "openai_realtime":
        rt_key = os.getenv("OPENAI_REALTIME_API_KEY") or (
            settings.LLM_API_KEY if settings.LLM_PROVIDER == "openai" and settings.LLM_API_KEY else ""
        )
        if not rt_key:
            return {
                "provider": "openai_realtime",
                "status": "UNCONFIGURED",
                "fallback": "browser",
                "message": "OPENAI_REALTIME_API_KEY is not configured on backend; falling back cleanly to browser Web Speech / text mode.",
            }

        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = os.getenv("OPENAI_REALTIME_MODEL", "gpt-4o-realtime-preview")
        voice = os.getenv("OPENAI_REALTIME_VOICE", "verse")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{base_url}/realtime/sessions",
                    headers={
                        "Authorization": f"Bearer {rt_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "voice": voice,
                        "modalities": ["audio", "text"],
                        "instructions": (
                            "You are JARVIS for AI Financial OS. Be warm, concise, and factual. "
                            "Never execute or claim financial writes without explicit authenticated UI confirmation."
                        ),
                    },
                )
            if resp.status_code >= 400:
                return {
                    "provider": "openai_realtime",
                    "status": "FAILED",
                    "fallback": "browser",
                    "http_status": resp.status_code,
                    "message": f"Realtime provider returned HTTP {resp.status_code}; falling back to browser/text mode.",
                }
            data = resp.json()
            secret = data.get("client_secret") or {}
            if not secret.get("value"):
                return {
                    "provider": "openai_realtime",
                    "status": "FAILED",
                    "fallback": "browser",
                    "message": "Realtime provider response did not contain a valid ephemeral client_secret.",
                }
            return {
                "provider": "openai_realtime",
                "status": "AVAILABLE",
                "session_id": data.get("id"),
                "client_secret": secret.get("value"),
                "expires_at": secret.get("expires_at"),
                "model": data.get("model", model),
                "voice": data.get("voice", voice),
            }
        except Exception as exc:
            return {
                "provider": "openai_realtime",
                "status": "FAILED",
                "fallback": "browser",
                "message": f"Realtime session negotiation failed ({exc}); using browser/text fallback.",
            }

    return {
        "provider": "browser",
        "status": "AVAILABLE",
        "session_id": f"vs_{uuid.uuid4().hex[:12]}",
        "privacy_notice": "Browser Web Speech Recognition may process utterances through browser vendor speech services when mic is armed.",
    }
