"""Honest JARVIS capability discovery & optional realtime voice session issuance."""
import os
from typing import Any
from app.config import settings
from app.jarvis.schemas import CapabilityStatus
from app.jarvis.tools.registry import list_tool_specs


async def build_capabilities_manifest(current_user: dict, db) -> dict[str, Any]:
    paired_devices = await db.jarvis_devices.count_documents(
        {"user_id": current_user["_id"], "status": "PAIRED"}
    )
    has_llm = bool(settings.LLM_API_KEY or settings.OPENROUTER_API_KEY)
    has_openai_rt = bool(os.getenv("OPENAI_REALTIME_API_KEY") or (settings.LLM_PROVIDER == "openai" and settings.LLM_API_KEY))

    return {
        "product": "JARVIS Financial OS Controller",
        "version": "1.0.0",
        "activation_modes": {
            "text": {"status": CapabilityStatus.AVAILABLE.value},
            "push_to_talk": {"status": CapabilityStatus.AVAILABLE.value, "requires_browser_mic": True},
            "double_clap": {
                "status": CapabilityStatus.AVAILABLE.value,
                "processing": "local_web_audio_dsp",
                "requires_explicit_consent": True,
                "browser_background_limitation": "Browser tab may pause/suspend when minimized or closed.",
            },
            "wake_word": {
                "status": CapabilityStatus.AVAILABLE.value,
                "engine": "browser_speech_recognition_when_armed",
                "note": "Uses Web Speech API where browser supports it; degrades honestly to push-to-talk/text when unsupported.",
            },
        },
        "voice_providers": {
            "browser_stt_tts": {"status": CapabilityStatus.AVAILABLE.value},
            "openai_realtime": {
                "status": CapabilityStatus.AVAILABLE.value if has_openai_rt else CapabilityStatus.UNCONFIGURED.value,
                "note": "Requires OPENAI_REALTIME_API_KEY on backend." if not has_openai_rt else "Configured.",
            },
        },
        "llm_planner": {
            "status": CapabilityStatus.AVAILABLE.value if has_llm else CapabilityStatus.UNCONFIGURED.value,
            "provider": settings.LLM_PROVIDER,
            "deterministic_fallback": True,
        },
        "desktop_companion": {
            "status": CapabilityStatus.AVAILABLE.value if paired_devices > 0 else CapabilityStatus.OFFLINE.value,
            "paired_devices": paired_devices,
            "note": "Opt-in local Python tray agent required for Windows desktop control.",
        },
        "tools": list_tool_specs(),
    }
