# JARVIS V3 embodiment

The avatar is a local presentation client of the existing V2 controller. It never plans a task, creates an approval, opens a microphone, makes an LLM request, or writes financial data. `JarvisContext` remains responsible for those operations. No paid runtime or avatar SDK was added.

## Implementation phases

1. Discovery: started from clean `main`, `f0c0301`. Read the master specification, V2 controller, audio providers/DSP, UI dispatcher, global layout/theme, existing wealth renderer, backend graph/approvals/events and tests. Baseline five frontend tests passed. Created `codex/jarvis-v3-human-avatar`.
2. Vertical slice: licensed skinned human GLB, pure presentation reducer, live authenticated event adapter, lazy client canvas and preserved orb/text controls.
3. Animation: 30 real baked clips, facial morphs, speech lifecycle observation, persistent desk/laptop, hinge and keyboard targets, constrained offline arm baking, smooth camera and prop recovery.
4. Conversation: reused V2 dialogue/follow-up handling; added professional AI persona guidance to the existing structured planner call. No second conversation engine.
5. Reliability: bounded run cursors, terminal replay guard, correlated utterances, session-generation guards, scoped appearance preferences, reduced motion, renderer cleanup/context-loss fallback, unit/mixer and production-browser tests.

During implementation a concurrent task changed the checkout back to `main` and committed the initial avatar slice together with Gemini-provider work as `887c69f`. Those edits were preserved. See VALIDATION for final delivery state. No reset, stash, merge or push was performed by the avatar task.

## Event mapping

| Existing source | Presentation behavior |
|---|---|
| `activateAssistant` after validated clap/wake/manual activation | Fresh UUID activation, one wave; no event for calibration-only claps |
| Browser TTS `onStart` | Correlated utterance begins; approximate mouth layer starts |
| Browser TTS `onEnd`/error/guard cancellation | Matching utterance stops; old callbacks ignored |
| Stop, typed submission, explicit PTT or STT interim | Interrupt wave/speech; existing V2 stops the actual provider |
| Authenticated `/jarvis/events` → `run.started` | Select newest observed run; no typing yet |
| `step.started`, `tool.completed`, `tool.failed` | Actual running tool and outcome; open laptop, type, then read during a prolonged step; failures stop work |
| `approval.required` or snapshot `AWAITING_APPROVAL` | Stop typing, retain open laptop, patient pose |
| `approval.executing` | Emitted only after backend approval claim; resume work |
| Generic `run.completed` | Inspect attached status; approval/clarification never count as success |
| HTTP run snapshot + actual UI dispatcher receipt | Pending UI blocks success; failed/queued/unsupported receipts cannot produce success |
| Approval API result `executed` with result | Commit outcome, subject to UI receipts; failure cannot be replaced by an optimistic phrase |
| Cancel API/status | Show actual reported terminal state; never imply rollback |
| Logout/auth identity changes | Abort feed, stop observers/audio, invalidate async callbacks and clear presentation memory |

The live user feed is necessary because `/commands` returns only after graph execution. The existing per-run feed remains the replay path. The observer reconnects with bounded backoff; authoritative command snapshots override replayed work. Browser receipts attest UI effects only and cannot authorize a backend mutation.

Conversation and task phases are independent. The newest observed run is selected visually; other runs remain in the existing timeline. Priority is disabled, recovery, listening, approval/clarification, speech, work, thought and standby. The reducer stores no transcript, financial amount or model-supplied expression commands. Only locally authored presentation rules affect the rig.

```mermaid
flowchart LR
  V2[V2 controller and providers] --> A[Read-only event adapter]
  E[Authenticated execution events and receipts] --> A
  A --> R[Pure bounded reducer]
  R --> D[One animation mixer and director]
  D --> H[Skinned human and face]
  D --> P[Desk and hinged laptop]
  R --> S[Accessible status]
```

## Rendering and preferences

`JarvisAvatarPanel` dynamically imports the client canvas. There is one renderer while the console avatar is visible; switching mode, changing tabs, minimizing or unmounting disposes it. Route navigation leaves the global controller intact. One clamped clock drives the mixer, face and props. Visibility pauses RAF. Geometry, textures, skeleton textures, mixer bindings, resize observer, context listener and renderer are disposed. Late asset loads are disposed too.

Human/orb/text, Auto/Low/Medium/High quality, reduced motion, neutral expressions and gesture intensity are harmless local preferences keyed by authenticated user ID. The OS motion preference is the initial default. Mode switches do not call audio APIs. Existing captions, timeline, approval UI and voice diagnostics remain available. A scoped light-theme HUD fix keeps its text readable. `skipTrailingSlashRedirect` preserves FastAPI collection URLs through the same-origin proxy, avoiding lost authentication on a redirect to the backend origin.

Quality caps: low 20 FPS / DPR 1, medium 30 FPS / DPR 1.5, high 60 FPS / DPR ≤2, auto 30 FPS / DPR 1.25 reducing to 1 under measured load. These are caps, not guaranteed hardware performance. The canvas exposes local non-sensitive timing/resource counters for verification, with no telemetry upload.

## Security and fallback

Manifest URL is fixed to an approved local GLB. Payloads are bounded to 16 MB; external images/buffers, unexpected extensions and missing clips/bones/anchors are rejected. Assets contain embedded textures and data, not executable scripts. No webcam, voice clone, ambient-audio retention or new mic session is introduced. Generated presentation metadata has no execution path. Financial authorization, RBAC, tenant isolation, immutable proposals and idempotency remain backend-owned.

Asset/WebGL failure affects only the decorative canvas. Orb/text and all existing commands/approvals remain usable. No fabricated task percentages or financial values appear on the laptop. Physical mic, live speech, desktop companion and representative-GPU checks are explicitly separate from synthetic tests.
