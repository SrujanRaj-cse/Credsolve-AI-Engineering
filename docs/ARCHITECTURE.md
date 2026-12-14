# Architecture

ResolveDesk is an AI-assisted operations control room. A request is a durable case, not a chat-only session. The interface keeps the request, evidence, open questions, decision trail, approvals, PRD/tickets, and current owner visible together.

## Runtime
- Python 3.10+ standard-library HTTP server and SQLite: no third-party runtime dependencies.
- Static responsive HTML/CSS/JavaScript served by the same origin; JSON API.
- `agent.py` runs an OpenAI-compatible tool-calling loop through `urllib`; default provider is Groq and default model is `openai/gpt-oss-120b`. `LLM_BASE_URL` and `LLM_API_KEY` allow provider swapping. Tool rounds and request timeout are bounded.
- SQLite persists cases, messages, event/audit records, approvals, immutable PRD versions, structured tickets, and source-attributed knowledge. Foreign keys and transactional context managers protect workflow changes.

## Request lifecycle
`intake → clarify → investigate / shape PRD → approval → validate → follow-up → resolved or escalated`

Intake and follow-up share the case history and structured state. Facts carry sources; assumptions, open questions, decisions, asked questions, and classification reasons are persisted. Tool calls/results are written to the case trail and per-case telemetry. Requesters see only their own cases through dashboard/list, case detail, messages, similar-case search, and case database tools. Stakeholder contradiction checks use the LLM; provider failure leaves the case in `needs_human_review` and blocks approval. The sandbox app has a SQLite database, read-only API, JSON request logs, tests, a timezone defect, a policy-driven calling restriction, and tests that reject a simplistic date-window fix. Investigation clones it to a case-specific temporary directory. Reproduction, API execution, and test suites run as child processes with a minimal environment that excludes application secrets. Agent patches are confined to `application.py` in that copy; up to three actual test attempts produce either an approval diff or an escalation record. Approved PRD versions create structured tickets; the local scheduler writes in-app approval, due-date, and validation reminders. It does not send external notifications. Human corrections and requester-validated outcomes enter the knowledge table with source and date; retrieval flags potential conflicts and entries older than 180 days. User records store PBKDF2 password hashes; opaque sessions are server-side and role checks use only the active session identity. Evaluation has 60 labelled cases and can run all five UI scenario inputs through `run_agent`; bug-classified scenarios go through real sandbox repair and tests. Live results are skipped when credentials are not available to the process. Every decision and workflow change is recorded.

## Safety and resilience
- Input length/type validation, parameterized SQL, JSON errors, request logging, and bounded Groq calls.
- Malformed, unavailable, or timed-out provider responses fall back to local logic with per-case degraded status and reason.
- Role checks, table allowlists, case approval checks, and sandbox path checks are enforced in tool dispatch code. Retrieved messages, documents, and tool outputs are marked as untrusted evidence in the agent instructions and are escaped in the UI.
- Sandbox test output comes from subprocess execution of the sandbox's unittest suite. Delivery can be manually recorded for an artifact; this is not an external deployment integration.
- Conflicts are stored as separate stakeholder positions. Approval is blocked until an explicit, attributable reconciliation is recorded; original views remain in history.
- Knowledge is sourced from curated sample cases and rules; conflicts are explicit and human-reviewable.

## Limits
Sandbox evidence uses seeded local data rather than a real company’s logs, repositories, APIs, or deployment system. PRs and tickets are local artifacts. Accounts must be configured through `RESOLVEDESK_USERS`; real integrations require credentials, scopes, and deployment approval. Live-model repair still requires a configured provider key; if unavailable, the case escalates with baseline test output and no patch is claimed.
