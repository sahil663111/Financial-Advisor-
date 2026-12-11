# JARVIS — Architecture Overview

## 1. Layered System Control Architecture
JARVIS acts as a permission-controlled operating layer over the existing Financial OS, cleanly separated into five isolated layers:

```mermaid
flowchart TD
    A[Text Input / Push-to-Talk] --> C[Input & Context Gateway]
    B[Double-Clap DSP / Wake Word] --> D[Wake State Machine]
    D --> E[Web Speech STT Provider]
    E --> C
    C --> F["Authenticated JARVIS API (/api/v1/jarvis)"]
    F --> G[MongoDB Thread Memory & Turn State]
    F --> H[Prompt-Injection & Cross-User Guard]
    H --> I[LangGraph Supervisor Graph]
    I --> J[Hybrid Deterministic + LLM Planner]
    J --> K[Typed Allowlisted Tool Registry]
    K --> L{Execution Policy & RBAC}
    L -- UI_ONLY / READ --> M[Existing Domain Services / UI Action Dispatcher]
    L -- APPROVAL_REQUIRED --> N[jarvis_approvals PENDING_APPROVAL]
    N -- Authenticated Approve --> O[Compare-and-Set Revalidate & Commit]
    O --> M
    M --> P[Sequenced SSE & WebSocket Event Stream]
    P --> Q[HUD Overlay + Speech Synthesis + Audit Receipt]
```

## 2. Backend Modules (`backend/app/jarvis/`)
- **`schemas.py`**: Strict `extra="forbid"` request envelopes (`CommandRequest`, `ApprovalDecisionRequest`, `FrontendContextEnvelope`, `ExecutionPlan`, `AlertRuleRequest`, `PreferencesRequest`).
- **`permissions.py`**: Prompt-injection detector (`inspect_prompt_safety`), session identity binding (`user_id` strictly from JWT), and organization RBAC verifier (`resolve_and_authorize_org`, failing closed on unauthorized or invalid `org_id`).
- **`approvals.py`**: Immutable proposal persistence with SHA-256 `canonical_digest`, conversational superseding (`SUPERSEDED`), expiry (`15m`), and atomic `find_one_and_update` claim semantics.
- **`tools/registry.py`**: Typed allowlisted tool registry (`ui.navigate`, `ui.set_filter`, `ui.set_date_range`, `ui.open_modal`, `ui.fill_form`, `ui.highlight`, `ui.disarm_mic`, `system.capabilities_summary`, `preference.update`, personal/business/Twin/ML/desktop handlers).
- **`planner.py`**: Hybrid Dialogue Supervisor + deterministic planner + optional structured LLM planner (`GREETING`, `SMALL_TALK`, `FINANCIAL_ADVICE`, `EXPLAIN_SCREEN`, `SLEEP`, `CANCEL`, `HELP`, `CLARIFICATION`, `UNSUPPORTED`, `TASK_REQUEST`, `FOLLOW_UP`, `CORRECTION`).
- **`orchestrator.py` & `approvals.py`**: Two-phase approval outbox (`PENDING_APPROVAL -> EXECUTING -> APPROVED | EXECUTION_FAILED`), stale digest/version guard, compiled LangGraph `StateGraph` supporting 12 steps, `suggested_budget` advice-to-approval memory, and monotonic SSE/WS streaming (`events.py`).
- **`alerts.py`**: Timezone-aware quiet-hours alert evaluation separated from push delivery + durable distributed-lease background worker (`run_proactive_worker_loop` launched in `main.py` lifespan).
- **`voice.py` & `router.py`**: Server-side OpenAI Realtime `/v1/realtime/sessions` ephemeral secret issuance (clean `UNCONFIGURED` fallback), WS first-message auth handshake, and device-authenticated desktop polling/heartbeat/receipt APIs.

## 3. Frontend & Companion Modules
- **`contexts/JarvisContext.tsx`**: Centralized assistant/audio state machine (`DISABLED -> STANDBY -> ARMING -> ARMED -> FIRST_CLAP -> ACTIVATING -> GREETING -> LISTENING -> THINKING -> EXECUTING -> AWAITING_APPROVAL -> SPEAKING -> PAUSED/ERROR`), pulled `AudioWorkletNode` zero-gain sink, 850ms no-frame watchdog -> `AnalyserNode` fallback, sample-index timing, 15Hz throttled UI telemetry, guided 5-pair calibration wizard, consented continuous `WebSpeechWakeWordProvider`, and multi-turn conversational restart.
- **`lib/jarvis/actions.ts`**: Strict `ROUTE_PATHS` allowlist verification (`waitForRoute` + `waitForAdapter`), `ui.fill_form`, `ui.highlight`, `applyDateRange`, `getContext`, and differentiated `QUEUED`/`DISPATCHED`/`SUCCEEDED`/`FAILED`/`UNSUPPORTED` receipts.
- **`components/jarvis/`**: `JarvisOrb.tsx`, `ClapCalibration.tsx` (with full Audio Diagnostics & device picker), and `JarvisOverlay.tsx`.
- **`desktop-agent/`**: Optional Windows daemon (`agent.py`, `security.py`, `clap_dsp.py`) with pairing, heartbeat, job polling/claim/receipt, allowlisted `shell=False` app launch, and opt-in local audio double-clap wake.
