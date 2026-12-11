"""Honest JARVIS capability discovery, realtime voice state, and proactive worker health."""
from datetime import datetime
import os
from typing import Any
from app.config import settings
from app.jarvis.alerts import get_worker_health
from app.jarvis.schemas import CapabilityStatus
from app.jarvis.tools.registry import list_tool_specs


async def build_capabilities_manifest(current_user: dict, db) -> dict[str, Any]:
    now = datetime.utcnow()
    paired_devices = await db.jarvis_devices.count_documents(
        {"user_id": current_user["_id"], "status": "PAIRED"}
    )
    live_devices = 0
    async for dev in db.jarvis_devices.find({"user_id": current_user["_id"], "status": "PAIRED"}):
        ls = dev.get("last_seen_at")
        if isinstance(ls, datetime) and (now - ls).total_seconds() <= 90:
            live_devices += 1

    has_llm = bool(settings.LLM_API_KEY or settings.OPENROUTER_API_KEY)
    has_openai_rt = bool(os.getenv("OPENAI_REALTIME_API_KEY") or (settings.LLM_PROVIDER == "openai" and settings.LLM_API_KEY))
    worker_health = await get_worker_health(db)

    return {
        "product": "JARVIS Financial OS Controller",
        "version": "2.0.0",
        "activation_modes": {
            "text": {"status": CapabilityStatus.AVAILABLE.value},
            "push_to_talk": {"status": CapabilityStatus.AVAILABLE.value, "requires_browser_mic": True},
            "double_clap": {
                "status": CapabilityStatus.AVAILABLE.value,
                "processing": "local_web_audio_dsp_worklet_sink",
                "requires_explicit_consent": True,
                "browser_background_limitation": "Browser tab pauses audio capture when minimized or closed (`PAUSED`).",
            },
            "wake_word": {
                "status": CapabilityStatus.AVAILABLE.value,
                "engine": "browser_speech_recognition_when_armed",
                "note": "Uses Web Speech API when browser supports it (routes speech through browser speech service); falls back cleanly to push-to-talk/text.",
            },
        },
        "voice_providers": {
            "browser_stt_tts": {"status": CapabilityStatus.AVAILABLE.value},
            "openai_realtime": {
                "status": CapabilityStatus.AVAILABLE.value if has_openai_rt else CapabilityStatus.UNCONFIGURED.value,
                "note": "Configured with server-side session endpoint." if has_openai_rt else "Requires OPENAI_REALTIME_API_KEY on backend.",
            },
        },
        "llm_planner": {
            "status": CapabilityStatus.AVAILABLE.value if has_llm else CapabilityStatus.UNCONFIGURED.value,
            "provider": settings.LLM_PROVIDER,
            "deterministic_fallback": True,
        },
        "proactive_worker": worker_health,
        "desktop_companion": {
            "status": CapabilityStatus.AVAILABLE.value if live_devices > 0 else CapabilityStatus.OFFLINE.value,
            "paired_devices": paired_devices,
            "live_devices": live_devices,
            "note": "Opt-in local Python tray/daemon required for Windows desktop actions & offline-tab wake.",
        },
        "tools": list_tool_specs(),
    }
