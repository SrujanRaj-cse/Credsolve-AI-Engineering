# API reference

Base URL: `http://127.0.0.1:8000`. JSON responses. Errors use `{ "error": "..." }`. Mutations accept `X-Role: requester|product|engineer|admin`; defaults to requester. This role header is demonstration RBAC only.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Service/provider status |
| GET | `/api/dashboard` | Cases, counts, knowledge count, provider |
| GET | `/api/cases/{id}` | Case with messages, events, artifacts |
| POST | `/api/cases` | Create request; body `{title?, description}` (8–2,000 chars) |
| POST | `/api/cases/{id}/messages` | Add requester context; body `{message, author?}` |
| POST | `/api/cases/{id}/action` | Advance a case workflow (actions below) |
| POST | `/api/demo/{scenario}` | Create a guided case |
| GET | `/api/knowledge` | Curated sample memories |
| GET | `/api/evaluation` | Deterministic evaluation results |

Supported demo scenario slugs: `ambiguous-bug`, `ambiguous-requirement`, `after-hours`, `conflict`, `failed-fix`.

Action bodies:

- `{ "action":"investigate" }` — create sandbox/knowledge evidence.
- `{ "action":"propose_fix" }` — engineer/admin only; add a sandbox patch proposal.
- `{ "action":"run_tests", "pass":false, "output":"..." }` — engineer/admin only; failures escalate and preserve output; passing still requires approval.
- `{ "action":"approve_fix", "approved":true }` — product/engineer/admin only; creates a local review packet, never a deployment.
- `{ "action":"prd" }` — draft/update the living PRD.
- `{ "action":"stakeholder", "stakeholder":"...", "position":"..." }` — add a position; conflict remains open.
- `{ "action":"approve_prd", "approved":true }` — product/engineer/admin only; blocked while conflict exists; creates a local engineering ticket after approval.
- `{ "action":"change_status", "status":"...", "validated":true, "successful":false }` — privileged status update; unresolved requester validation reopens a resolved case.

Statuses: `clarifying`, `investigating`, `awaiting_approval`, `in_progress`, `escalated`, `resolved`. No endpoint deploys to production.
- `{ "action":"reconcile_conflict", "resolution":"..." }` — product/admin only; records the agreed scope and actor while preserving both original positions. Requires an open conflict and at least 10 characters.
