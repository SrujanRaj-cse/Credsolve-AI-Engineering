# API reference

Base URL: `http://127.0.0.1:8000`. JSON responses. Errors use `{ "error": "..." }`. Sign in via `/api/login`; authenticated requests use the server-issued HttpOnly session cookie. `X-Role` and `X-User-ID` are ignored. Roles and case ownership come from the session user record.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Service/provider status |
| GET | `/api/session` | Current authenticated session, if present |
| POST | `/api/login` | Authenticate `{username,password}` and set session cookie |
| POST | `/api/logout` | Revoke current session and clear cookie |
| GET | `/api/dashboard` | Cases, counts, knowledge count, provider |
| GET | `/api/cases/{id}` | Case with messages, events, artifacts |
| POST | `/api/cases` | Create request; body `{title?, description}` (8–2,000 chars) |
| POST | `/api/cases/{id}/messages` | Add requester context; body `{message, author?}` |
| POST | `/api/cases/{id}/action` | Advance a case workflow (actions below) |
| POST | `/api/demo/{scenario}` | Create a guided case |
| GET | `/api/knowledge` | Curated sample memories |
| GET | `/api/evaluation` | 60-case labelled local results and deterministic policy checks |
| GET | `/api/evaluation?live=1` | Admin-only, opt-in 60-request live model classification evaluation |

Supported demo scenario slugs: `ambiguous-bug`, `ambiguous-requirement`, `after-hours`, `conflict`, `failed-fix`.

Action bodies:

- `{ "action":"investigate" }` — creates a clean disposable copy of `sandbox_app`, reproduces relevant read-only API behavior, collects sandbox logs, and runs the sandbox's real baseline tests.
- `{ "action":"propose_fix" }` — engineer/admin only; asks the configured LLM agent to inspect, patch, and run the sandbox tests, with at most three patch attempts. Success creates a diff and PR description for review; provider failure or exhausted attempts escalates with real evidence. No client-supplied test result is accepted.
- `{ "action":"run_tests" }` — engineer/admin only; runs the actual sandbox unittest suite and stores its output.
- `{ "action":"approve_fix", "approved":true }` — product/engineer/admin only; approves the sandbox diff and creates a local review packet, never a deployment.
- `{ "action":"prd" }` — create an immutable, numbered PRD version, preserving earlier decisions.
- `{ "action":"stakeholder", "stakeholder":"...", "position":"..." }` — add a position; conflict remains open.
- `{ "action":"approve_prd", "approved":true }` — product/engineer/admin only; blocked while conflict exists; idempotently creates one structured local ticket for that PRD version.
- `{ "action":"update_ticket", "ticket_id":1, "owner":"Asha", "status":"in_progress", "blockers":[], "due_date":"2027-01-01" }` — product/engineer/admin updates an approved ticket.
- `{ "action":"correct_answer", "correction":"Verified fact..." }` — owner or staff records attributed human correction for shared local retrieval.
- `{ "action":"record_delivery" }` — engineer/admin records delivery of an existing ticket or review artifact. This is a manual record, not a deployment integration.

The built-in scheduler runs every minute when the server is started directly. It writes in-app reminders for stale PRD approvals, overdue tickets, and requester validation. It does not send email or other external notifications. Successful requester validation saves a resolved-case knowledge record; failed validation reopens the case.

Live evaluation makes one provider request per labelled input. Provider failures are counted and retained. Tokens are reported only when returned by the API; cost is estimated only when the two `LLM_*_COST_PER_1M` rates are configured. The text-only run does not claim root-cause accuracy or executed-action safety.
- `{ "action":"change_status", "status":"...", "validated":true, "successful":false }` — only the case owner may validate; requires in-progress status and a manually recorded delivered artifact. Unsuccessful validation reopens the case.

Statuses: `clarifying`, `investigating`, `awaiting_approval`, `in_progress`, `escalated`, `resolved`. No endpoint deploys to production.
- `{ "action":"reconcile_conflict", "resolution":"..." }` — product/admin only; records the agreed scope and actor while preserving both original positions. Requires an open conflict and at least 10 characters.
