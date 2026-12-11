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
- **`tools/registry.py`**: Typed allowlisted tool registry delegating strictly to existing domain services (`expenses.router.create_expense`, `budgets.router`, `subscriptions.router`, `goals.router`, `simulations.router`, `twin.service`, `business.ml.*`, `business.finance.*`, `langgraph_advisor`).
- **`planner.py`**: Fast deterministic intent/entity/reference planner plus optional structured JSON LLM planning (`app.utils.llm.generate_text`).
- **`orchestrator.py`**: Compiled LangGraph `StateGraph` (`normalize_and_safety -> plan_node -> execute_node -> synthesize_node`) emitting monotonic sequenced events (`jarvis_events`), persisting thread history (`jarvis_threads`, `jarvis_messages`), and preventing duplicate mutations (`jarvis_idempotency`).
- **`alerts.py`**: Durable proactive monitor evaluating user-authorized alert rules (`LOW_CASH_RUNWAY`, `BUDGET_UTILIZATION`, `INVOICE_DELAY_RISK`, `SUBSCRIPTION_DUE`, `ML_DRIFT`) with deduplication keys, cooldowns, and quiet hours.
- **`router.py`**: Versioned `/api/v1/jarvis` endpoints including header-authenticated SSE (`/runs/{run_id}/events`, `/events`) and JWT-verified WebSocket (`/ws`).

## 3. Frontend Modules (`frontend/src/`)
- **`contexts/JarvisContext.tsx`**: Single global provider mounted inside `RootLayout` (`AuthProvider`) preserving voice/microphone state, thread context, active org, filters, and approvals across `/individual/*` and `/business/*` navigation.
- **`lib/jarvis/audio/clapDetector.ts` & `public/worklets/clap-processor.js`**: Local Web Audio PCM DSP detector with adaptive noise floor, crest-factor filtering, sustained-sound/clipping rejection, reverberation debounce, inter-clap timing window, and cooldown.
- **`lib/jarvis/actions.ts`**: Typed UI action dispatcher invoking registered `PageAdapter` hooks (`expenses/page.tsx`, theme/privacy context, router navigation, and header-authenticated report blob downloads).
- **`components/jarvis/`**: `JarvisOrb.tsx`, `ClapCalibration.tsx`, and `JarvisOverlay.tsx`.
