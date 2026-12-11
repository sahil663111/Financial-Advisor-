"""
Voice Provider Session Helper (Gemini-first + Browser STT/TTS, optional OpenAI Realtime).
Never uses OpenAI unless explicitly requested AND configured with OPENAI_REALTIME_API_KEY.
Never generates fake local realtime tokens or exposes long-lived backend API keys to clients.
"""
import os
import uuid
from typing import Any
import httpx

from app.config import settings
from app.utils.llm import get_gemini_runtime_status


async def issue_voice_session_info(provider: str = "browser") -> dict[str, Any]:
    if provider == "gemini":
        gem = get_gemini_runtime_status()
        if gem["configured_keys_count"] == 0:
            return {
                "provider": "gemini",
                "status": "UNCONFIGURED",
                "fallback": "browser",
                "message": "No Gemini API keys configured on backend; using browser STT/TTS + deterministic JARVIS mode.",
            }
        return {
            "provider": "gemini",
            "status": "AVAILABLE",
            "session_id": f"gv_{uuid.uuid4().hex[:12]}",
            "transport": "browser_stt_tts_with_gemini_backend",
            "primary_model": gem["primary_model"],
            "fallback_model": gem["fallback_model"],
            "configured_keys_count": gem["configured_keys_count"],
            "privacy_notice": "Browser microphone speech-to-text stays on client until transcript is sent to your authenticated JARVIS Gemini backend.",
        }

    if provider == "openai_realtime":
        rt_key = os.getenv("OPENAI_REALTIME_API_KEY", "").strip()
        if not rt_key:
            return {
                "provider": "openai_realtime",
                "status": "UNCONFIGURED",
                "fallback": "gemini" if settings.gemini_api_keys_list else "browser",
                "message": "OpenAI Realtime is not configured (Gemini provider is active). Falling back to browser/Gemini voice mode.",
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
