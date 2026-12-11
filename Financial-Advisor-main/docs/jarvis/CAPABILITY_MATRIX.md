# JARVIS V2 — Honest Capability & Evidence Matrix

Statuses strictly follow engineering verification boundaries:
- `IMPLEMENTED`: Code implemented and integrated.
- `TESTED_SYNTHETIC`: Verified against deterministic synthetic fixtures / mock DB / in-memory test harnesses.
- `TESTED_BROWSER`: Verified in real Chromium (`--headless=new`) against built Next.js + FastAPI.
- `TESTED_PHYSICAL`: Verified on physical hardware microphone/speaker in room conditions.
- `UNCONFIGURED`: External credential not configured cleanly; graceful fallback active.

| Capability | Status | Exact Verification Basis |
| :--- | :--- | :--- |
| Text Assistant & Multi-Turn Dialogue | `TESTED_BROWSER` | `eval_jarvis_v2.py` (`300/300`), `test_jarvis_controller.py`, Headless Chrome E2E |
| AudioWorklet + Zero-Gain Sink + Fallback | `TESTED_BROWSER` | Chrome E2E with `--use-file-for-fake-audio-capture` driving 48kHz double-clap WAV through real Web Audio graph (`chrome_fake_audio_worklet_sink_double_clap_wake_and_greeting`) |
| Double-Clap DSP Engine & Calibration | `TESTED_SYNTHETIC` | `tests/jarvis.test.mjs` (`5/5` passed across silence, single clap, echo, quiet laptop peak, sustained noise, continuous clipping, cooldown, gating, frame ordering) |
| Physical Room Mic Claps (30+ trials) | `UNVERIFIED_ON_HARDWARE` | Requires interactive user microphone trial using `Voice & Diag -> Start Calibration` |
| Browser Web Speech STT/TTS & Wake Word | `IMPLEMENTED` / `TESTED_SYNTHETIC` | `extractWakeTrailingCommand` tested in `jarvis.test.mjs`; browser SpeechRecognition vendor engine unavailable in offline headless CI |
| OpenAI Realtime Voice Ephemeral Session | `UNCONFIGURED` | Calls `/v1/realtime/sessions` when `OPENAI_REALTIME_API_KEY` set; verified clean `UNCONFIGURED` fallback without fake `rt_` tokens |
| Cross-Page UI Control & Page Adapters | `TESTED_BROWSER` | `actions.ts` verified across allowlist routes, adapter wait (`waitForAdapter`), `applyFilter`, `fillForm`, `highlight`, `UNSUPPORTED` receipts |
| Financial Writes, Approvals & Outbox | `TESTED_SYNTHETIC` + `TESTED_BROWSER` | Atomic CAS + `EXECUTING` outbox, stale digest `409`, duplicate fingerprint suppression verified in `pytest` & Chrome E2E |
| Financial Twin Multi-Hire & CFO ML | `TESTED_SYNTHETIC` | `2 people @ ₹30k` (`₹60,000` hire, `0` withdrawal) + `simulate_financial_twin` + synthetic ML models verified in `pytest` |
| Proactive Alert Worker & Quiet Hours | `TESTED_SYNTHETIC` | Distributed lease (`jarvis_worker_leases`), timezone quiet-hours suppression, dedupe tested in `test_jarvis_controller.py` |
| Desktop Companion Pair/Poll/Security | `TESTED_SYNTHETIC` | Server pair/heartbeat/claim/receipt/expiry/revocation + `security.py` allowlist verified in `pytest`; live `sounddevice` daemon requires Windows user test |
