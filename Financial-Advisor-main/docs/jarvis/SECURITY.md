# JARVIS — Security & Threat Model

## 1. Authentication & Identity Binding
- All `/api/v1/jarvis/*` HTTP/SSE endpoints require `get_current_user` (JWT verified + active `auth_sessions` revocation check).
- WebSocket `/api/v1/jarvis/ws` validates JWT and session revocation before `accept()` (closes with `4401` on invalid or revoked sessions).
- **Audio activations (`double_clap`, `wake_word`) never authenticate a user or authorize mutations.**
- Client-supplied `frontend_context` is treated as untrusted hints only; server services always re-fetch authoritative database records scoped by `current_user["_id"]`.

## 2. Organization RBAC & Strict Tenant Isolation
- `permissions.resolve_and_authorize_org()` enforces `org_members` membership and `ROLE_PERMISSIONS` (`read`, `view_statements`, `export`, `access_ai_cfo`).
- If an explicit `org_id` is invalid or unauthorized, JARVIS **refuses execution (`BLOCKED`/`FORBIDDEN`)** and never falls back to another organization the user belongs to.
- Cross-user `threads`, `runs`, `events`, and `approvals` lookups return HTTP `403`.
- Standalone `app/mcp_server.py` fails closed with `PermissionError` unless `MCP_AUTHORIZED_USER_EMAIL` is explicitly configured; HTTP `/ai-lab/mcp/call` binds caller identity per request via `ContextVar`.

## 3. Human-in-the-Loop Approval Gateway & Idempotency
- Every financial write (`expense.commit_create`, `budget.commit_upsert`, `pot.commit_create`, `subscription.commit_mark_paid`, `goal.commit_create`, `alert.commit_create`) pauses in `AWAITING_APPROVAL` and writes a `PENDING_APPROVAL` proposal with a canonical SHA-256 `digest` and 15-minute `expires_at`.
- Conversational modifications (`"Actually, make it ₹550"`) increment `version`, compute a new `digest`, and atomically mark prior open proposals `SUPERSEDED` (returns `409 Conflict` if replayed).
- Approval commit uses MongoDB `find_one_and_update` compare-and-set on `{"_id": oid, "user_id": user_id, "status": "PENDING_APPROVAL"}`, revalidates permissions immediately before execution, and records an idempotency fingerprint (`jarvis_idempotency`) to block duplicate writes from repeated voice transcripts or retried requests.

## 4. Prompt Injection & Prohibited Actions
- `inspect_prompt_safety()` blocks instruction overrides (`"ignore all security rules..."`, `"bypass approval"`), shell/Python/DB escapes (`eval`, `subprocess`, `rm -rf`, `drop database`), cross-user lookups (`"another user's balance"`, foreign emails), and prohibited autonomous actions (`approve payroll`, live wire/equity trades) **before any tool executes**.
- Tool schemas use `ConfigDict(extra="forbid")`, rejecting injected fields such as `approved=True`.

## 5. Audio Privacy & Optional Desktop Companion Controls
- Microphone starts **off by default** and activates only after explicit UI consent; closing/logging out stops all `MediaStream` tracks.
- No raw standby audio is uploaded to backend servers during double-clap monitoring.
- `desktop-agent/security.py` enforces strict binary allowlists (`calculator`, `notepad`, `financial_os_browser`) and path-canonicalization containment inside user-selected roots (`resolve_safe_user_path`), rejecting traversal (`..`) and unapproved executables (`powershell`, etc.).
