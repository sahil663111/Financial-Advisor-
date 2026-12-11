# JARVIS V2 — Release & Manual Hardware Verification Checklist

## Automated Pre-Release Gates (Observed Passing on `feat/jarvis-v2`)
- [x] `pytest tests/ -v` passes all **48/48** backend tests without `.env` overrides (`tests/conftest.py`).
- [x] `scripts/eval_jarvis.py` passes **330/330** deterministic planner cases (`failure_count: 0`).
- [x] `scripts/eval_jarvis_v2.py` passes **300/300** V2 dialogue, task, boundary, and adversarial cases (`failure_count: 0`).
- [x] `scripts/eval_nlp_500.py` passes **660** independent NLP benchmark cases (`0.9083` category accuracy, `1.0` amount/intent/payment).
- [x] `node --test tests/utils.test.mjs tests/jarvis.test.mjs` passes **5/5** frontend DSP/UI/API tests.
- [x] `npx tsc --noEmit` & `npm run build` build cleanly (`50/50` routes, `0` TS errors).
- [x] ESLint passes with `0` errors on all JARVIS core modules and modified pages.
- [x] Headless Chrome Fake-Audio E2E passes full audio worklet -> clap wake -> greeting -> navigation/filter -> approval persistence flow.

## Manual Hardware & Production Environment Acceptance (User Action Required)
- [ ] **Physical Microphone Double-Clap Trial**: Open `Ctrl+J -> Voice & Diag`, accept mic consent, run **Start Calibration** (4s quiet ambient + 5 deliberate clap pairs across quiet and noisy room conditions; target >=90% recall across 30 trials).
- [ ] **Live Speech Recognition & Wake Word**: Test `"Hey Jarvis, open expenses"` and multi-turn conversation in Chrome/Edge on HTTPS or `localhost`.
- [ ] **Optional Paid Providers**: Set `LLM_API_KEY` (valid Gemini/OpenAI key) and optionally `OPENAI_REALTIME_API_KEY` in production secret manager if cloud realtime voice is desired.
- [ ] **Production MongoDB Replica Set**: Ensure real MongoDB `MONGODB_URI` points to your replica set (`ENVIRONMENT=production`) before deploy.
- [ ] **Real Business ML Training**: Retrain `invoice_delay` and categorization models on verified non-synthetic customer history before promoting ML models to production.
