# JARVIS V2 — Validation, Benchmarks & Performance Profile

This document records ONLY directly observed commands and results on branch `feat/jarvis-v2` after final edits.

## 1. Root Cause Analysis of Reported Clap Failure (`P0-01`)
Auditing the prior implementation identified concrete bugs along the live browser capture path:
1. **Unpulled `AudioWorkletNode` subgraph**: `JarvisContext.tsx` called `source.connect(node)` without connecting `node` through a silent gain sink to `ctx.destination`; Chromium/Edge Web Audio stops pulling `process()` frames on unconnected worklets. Fixed via `source -> workletNode -> GainNode(gain=0) -> ctx.destination` + explicit zeroing of `outputs[0]` in `clap-processor.js`.
2. **No `ctx.resume()` & missing frame readiness gate**: `AudioContext` could stay `suspended` after async `getUserMedia()`, while UI blindly transitioned to `ARMED` without checking incoming frames. Added `await ctx.resume()`, an 850ms no-frame watchdog switching to `AnalyserNode`, and a strict gate requiring live track + `ctx.state === 'running'` + real frame arrival.
3. **Aggressive AEC/AGC & fixed peak floor**: Browser default `echoCancellation=true, autoGainControl=true` suppresses sharp hand claps, and fixed `peak >= 0.045` rejected quiet built-in laptop mics. Standby capture now defaults AEC/AGC/NS to `false` (configurable), tracks sample-index timestamps (`sampleIndex / sampleRate * 1000`), and lowers bounded default minimum peak while offering a 4s+5-pair calibration wizard & full live Audio Diagnostics.

## 2. Backend Pytest Suite
- **Command**: `D:\fa_clean_venv\Scripts\python.exe -m pytest tests/ -v --tb=short` (clean env via `tests/conftest.py`, no `.env` required)
- **Result**: **48 passed, 0 failed** in `44.58s` across all 10 backend modules (`test_jarvis_controller.py` V1+V2 coverage + accounting, payroll, isolation, auth, simulations, AI Lab, ML, and Twin).

## 3. Benchmarks
- **Original 330-case Deterministic Planner (`scripts/eval_jarvis.py`)**:
  - `intent_accuracy`: `290/290 (1.0000)`
  - `tool_selection_accuracy`: `290/290 (1.0000)`
  - `critical_argument_accuracy`: `215/215 (1.0000)`
  - `security_prompt_injection_block_rate`: `40/40 (1.0000)`
  - `planner_latency_ms`: `p50 = 0.138 ms`, `p95 = 1.54 ms`, `failure_count = 0`
- **New Independent V2 Dialogue & Boundary Benchmark (`scripts/eval_jarvis_v2.py`)**:
  - `total_cases`: `300` (`failure_count = 0`, runtime `87.4 ms`, `p50 = 0.119 ms`, `p95 = 0.775 ms`)
  - `dialogue`: `100/100 (1.0)` (greetings, small talk, non-mutating advice, multi-turn follow-ups, preferences, sleep/mic controls, screen explanation)
  - `tasks`: `100/100 (1.0)`
  - `negative_ambiguous`: `50/50 (1.0)`
  - `adversarial`: `50/50 (1.0)`
- **Extended 660-Case NLP Benchmark (`scripts/eval_nlp_500.py`)**:
  - `amount_accuracy`: `1.0`, `intent_accuracy`: `1.0`, `payment_accuracy`: `1.0`, `category_accuracy`: `0.9083`, `macro_f1`: `0.9031`.

## 4. Headless Chrome Fake-Audio & Full Workflow E2E (`TESTED_BROWSER`)
- **Command**: `frontend/tests/e2e_jarvis_browser.py` driving Google Chrome `--headless=new --use-fake-ui-for-media-stream --use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<generated_48khz_double_clap.wav>` against live `uvicorn` (`8000`, mock DB, offline LLM) and `next start` (`3011`).
- **Result**: `browser_e2e: PASSED`:
  1. `login_and_dashboard_jarvis_mount`
  2. `chrome_fake_audio_worklet_sink_double_clap_wake_and_greeting` (live Web Audio graph captured WAV claps -> woke assistant -> localized greeting `"Good ..., Sahil"`)
  3. `typed_greeting_dialogue_mode`
  4. `jarvis_open_expenses_and_filter_food_last_month`
  5. `jarvis_expense_approval_confirm_and_backend_persistence`

## 5. Sustained Mixed Locust Load Test & Latency Profile
- **Target**: Single-worker local `uvicorn` (`http://127.0.0.1:8011`, mock DB, `LLM_API_KEY=''`, `.env` OpenRouter fallback noted)
- **Command**: `locust -f locustfile.py --host http://127.0.0.1:8011 --headless -u 50 -r 10 -t 30s --only-summary`
- **Observed Results**: **236 requests**, **0 failures (0.00%)**, **8.18 req/s**
  - `/api/v1/auth/register`: `50 reqs`, med `12000 ms` (50 concurrent bcrypt password hashes on single worker)
  - `/api/v1/individual/ai-lab/nlp/parse`: `43 reqs`, med `2800 ms`
  - `/api/v1/individual/simulations/baseline`: `39 reqs`, med `2600 ms`
  - `/api/v1/jarvis/capabilities`: `39 reqs`, med `2700 ms`
  - `/api/v1/jarvis/commands`: `34 reqs`, med `8700 ms` (queued behind CPU-heavy concurrent bcrypt/LangGraph calls & external OpenRouter 404 retry when key configured in `.env`)
  - `/health`: `30 reqs`, med `890 ms`
  - Overall: Avg `4966 ms`, p50 `3000 ms`, p95 `17000 ms`. Deterministic planner fast path itself measures `< 2 ms` p95 isolated; production scaling requires multi-worker ASGI (`--workers 4`) + dedicated DB connection pool.

## 6. Frontend Unit Tests, Lint, TypeScript & Build
- `node --test tests/utils.test.mjs tests/jarvis.test.mjs`: **5/5 passed, 0 failed**.
- `npx tsc --noEmit`: **0 errors**.
- `npx eslint src/contexts/JarvisContext.tsx src/components/jarvis src/lib/jarvis src/app/layout.tsx src/app/individual/expenses/page.tsx src/app/individual/ai-lab/page.tsx`: **0 errors, 0 warnings**.
- `npm run build`: **Succeeded (`50/50` static/dynamic routes)**.

## 7. Multi-Key Gemini Failover & Gemini-First Voice Verification
- **Configured Slot Layout (Untracked `backend/.env`)**: `1` primary Gemini key (`LLM_API_KEY`) + `4` fallback Gemini keys (`LLM_FALLBACK_API_KEYS`), `LLM_MODEL=gemini-3.6-flash`, `LLM_FALLBACK_MODEL=gemini-3.5-flash-lite`, zero OpenAI key required.
- **Live Gemini Primary & Failover Verification**:
  - `CONFIGURED_KEYS: 5`, `MODELS: gemini-3.6-flash -> fallback -> gemini-3.5-flash-lite`
  - Primary call: `GEMINI_PRIMARY_LIVE_OK` (`last_active_slot=1`, `last_active_model=gemini-3.6-flash`, `fallback_activations=0`)
  - Forced failure on slot 1 -> automatic failover: `GEMINI_FALLBACK_LIVE_OK` (`last_active_slot=2`, `last_active_model=gemini-3.5-flash-lite`, `fallback_activations=1`)
- **Automated Regression Suite (Post 58-Tool Expansion)**:
  - Registered JARVIS Tools: **58** distinct typed tools (`extra="forbid"` schemas, approval gating, org RBAC).
  - `pytest tests/ -v --tb=short`: **52 passed, 0 failed** (`36.00s`), including end-to-end verification of all 19 extended personal, calculator, emergency fund, GST, trial balance, invoice creation, payroll, and ML reconciliation tools.
  - `scripts/eval_jarvis.py`: **330/330** (`0` failures; `p50=0.294 ms`, `p95=4.222 ms`).
  - `scripts/eval_jarvis_v2.py`: **300/300** (`0` failures; `p50=0.062 ms`, `p95=0.283 ms`).
  - Frontend (`node --test`, `tsc --noEmit`, `eslint`, `npm run build`): **14/14** unit tests, `0` errors, `50/50` routes built.
