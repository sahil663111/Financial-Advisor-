# JARVIS — Setup, Calibration & Usage Guide

## 1. Environment Configuration
Add optional environment variables in `Financial-Advisor-main/backend/.env` (see `.env.example`):
- `LLM_PROVIDER` (`gemini` or `openai` / local LM Studio), `LLM_API_KEY` (primary Gemini key), `LLM_FALLBACK_API_KEYS` (optional comma-separated fallback Gemini keys), `LLM_MODEL` (e.g. `gemini-3.6-flash`), `LLM_FALLBACK_MODEL` (e.g. `gemini-3.5-flash-lite`), `OPENROUTER_API_KEY` (optional)
- Gemini-first voice session: `POST /api/v1/jarvis/voice/session?provider=gemini` checks `LLM_API_KEY` / `LLM_FALLBACK_API_KEYS` and reports `READY` when configured (no OpenAI key required); `provider=openai_realtime` remains optional via `OPENAI_REALTIME_API_KEY` and otherwise reports `UNCONFIGURED`, falling back to browser Web Speech / text.
- `MCP_AUTHORIZED_USER_EMAIL` (required when running standalone `python -m app.mcp_server` over stdio; fails closed if unset)

## 2. Clean Dependency Installation (Backend)
Because `C:\` may have limited temp/cache space on Windows, redirect `TEMP`/`TMP` to `D:\` if needed:
```powershell
pip install -r Financial-Advisor-main/backend/requirements-dev.txt
pip check
```

## 3. Browser Microphone & Double-Clap Setup
1. Sign in to the Financial OS web app (microphone capture is **always OFF by default** on login).
2. Click the floating JARVIS orb (`Ctrl+J`) and switch to **Voice & Claps**.
3. Read and check the explicit microphone consent disclosure, then click **Enable Microphone & Arm Clap Wake**.
4. Grant browser microphone permission when prompted.
5. Perform two deliberate claps (`150–700 ms` apart by default) in **Test-only calibration** mode to tune Sensitivity, Min/Max Gap, and Cooldown without triggering financial tools.
6. Uncheck **Test-only calibration** when ready.

### Browser Limitations
- Browsers throttle or pause Web Audio contexts when a tab is hidden or minimized (`PAUSED_BY_BROWSER`).
- Closed browser tabs cannot listen in the background.
- Speech Recognition (`SpeechRecognition`/`webkitSpeechRecognition`) availability varies by browser and may route audio through the browser vendor's speech service; text input and push-to-talk fallback are always available.

## 4. Optional Windows Desktop Companion (`desktop-agent/`)
Only required if you want local Windows allowlisted app launches (`calculator`, `notepad`, `financial_os_browser`) or local system stats:
```powershell
cd Financial-Advisor-main/desktop-agent
pip install -r requirements.txt
```
1. Sign in to Financial OS and call `POST /api/v1/jarvis/devices/pair/start` to get a 5-minute pairing code.
2. Exchange the code via `POST /api/v1/jarvis/devices/pair/complete` to obtain a revocable device token.
3. Without an active paired companion, desktop commands explicitly report `OFFLINE` / unavailable without faking execution.

## 5. Supported Commands Reference
- Navigation & Filters: `"Jarvis, open my dashboard"`, `"Open expenses and show only food from last month"`
- Personal Reads & Charts: `"How much did I spend this month?"`, `"Compare it with last month"`
- Writes (Approval Required): `"Add ₹450 for dinner at Swiggy yesterday using UPI"`, `"Actually, make it ₹550"`, `"Create a food budget of ₹5,000"`
- Financial Twin: `"Can I withdraw ₹40k for 6 months if sales fall 15%?"`
- Business CFO & Reports: `"Show my company's high-risk invoices"`, `"Prepare my monthly business review"`, `"Download profit and loss report as pdf"`
- Proactive Alerts: `"Tell me if my cash runway drops below two months"`
- Controls: `"Go to sleep"`, `"Stop"`, `"Enable privacy mode"`, `"Open Calculator on my PC"`
