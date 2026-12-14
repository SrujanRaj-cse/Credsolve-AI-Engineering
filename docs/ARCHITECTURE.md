# Architecture

ResolveDesk is an AI-assisted operations control room. A request is a durable case, not a chat-only session. The interface keeps the request, evidence, open questions, decision trail, approvals, PRD/tickets, and current owner visible together.

## Runtime
- Python 3.10+ standard-library HTTP server and SQLite: no third-party runtime dependencies.
- Static responsive HTML/CSS/JavaScript served by the same origin; JSON API.
- Groq chat completions through `urllib` with `GROQ_API_KEY` and configurable `GROQ_MODEL`; JSON mode, schema validation, and a bounded timeout. A deterministic policy engine handles offline intake and all safeguarded state transitions.
- SQLite persists cases, messages, event/audit records, approvals, artifacts, and curated knowledge. Foreign keys and transactional context managers protect workflow changes.

## Request lifecycle
`intake → clarify → investigate / shape PRD → approval → validate → follow-up → resolved or escalated`

Classification is revisitable as requester context arrives. Tool actions are explicit, traceable operations over the seeded sandbox and sample knowledge base. The role header enforces demonstration RBAC on protected actions. Every decision and workflow change is recorded. Proposed changes and generated tickets require human approval.

## Safety and resilience
- Input length/type validation, parameterized SQL, JSON errors, request logging, and bounded Groq calls.
- Malformed, unavailable, or timed-out Groq responses fall back to local logic with provider status metadata.
- Failed sandbox checks create an escalation and preserve failed proposals and evidence.
- Conflicts are stored as separate stakeholder positions. Approval is blocked until an explicit, attributable reconciliation is recorded; original views remain in history.
- Knowledge is sourced from curated sample cases and rules; conflicts are explicit and human-reviewable.

## Limits
The sandbox uses seeded synthetic service evidence rather than connecting to a real company’s logs, repositories, APIs, or deployment system. PRs and tickets are auditable local artifacts. Real integrations require credentials, scopes, identity integration, and deployment approval. Role selection is not production authentication.
