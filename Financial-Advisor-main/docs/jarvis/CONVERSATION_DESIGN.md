# JARVIS V2 — Conversational Dialogue & Memory Design

## 1. Typed Dialogue Decisions
Every utterance is classified into one of:
- `GREETING`, `SMALL_TALK`, `GENERAL_QUESTION`, `FINANCIAL_ADVICE`, `EXPLAIN_SCREEN`, `CLARIFICATION`, `TASK_REQUEST`, `FOLLOW_UP`, `CORRECTION`, `APPROVAL_DISCUSSION`, `CANCEL`, `SLEEP`, `HELP`, `UNSUPPORTED`.

Greetings (`"Hi Jarvis"`, `"Good evening"`, `"Are you there?"`) and social turns (`"How are you?"`, `"Thank you"`) NEVER execute financial tools or fabricate actions.

## 2. Greeting Personalization & Tone Controls
- Time-of-day greeting resolves in the user's browser/profile IANA timezone (`Asia/Kolkata` fallback), never server UTC.
- Name comes dynamically from `preferred_name` or authenticated `user.full_name` (never hardcoded).
- Tone preferences (`WARM`, `DIRECT`, `FORMAL`) and verbosity (`CONCISE`, `BALANCED`, `DETAILED`) persist in `jarvis_preferences` and can be updated naturally (`"Remember that I prefer short answers"`, `"Call me Arjun"`).

## 3. Advice vs Action Separation
- Asking `"I'm worried about how much I've been spending lately"` or `"Help me reduce my food expenses by 20%"` routes strictly to read-only analysis (`FINANCIAL_ADVICE`), calculates grounded numbers from real transactions, and stores the proposed target in `turn_state.suggested_budget` without staging unrequested database writes.
- Confirming `"Set the suggested food budget"` in the following turn converts that suggestion into a verifiable `PENDING_APPROVAL` proposal.

## 4. Conversation Lifecycle Controls
- **Stop talking** (`"Stop"`, `"Stop talking"`, `"Be quiet"`): cancels TTS/STT immediately with zero financial side effects.
- **Go to sleep** (`"Go to sleep"`, `"That's all, thanks. Go to sleep"`): exits active conversation while preserving opted-in armed standby (`ARMED`).
- **Turn off microphone** (`"Turn off microphone"`, `"Disable mic"`): releases all Web Audio nodes and `MediaStream` tracks (`STANDBY`).
