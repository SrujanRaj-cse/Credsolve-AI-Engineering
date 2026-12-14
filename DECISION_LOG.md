# Decision log

| Decision | Chosen | Considered / rejected | Reason |
|---|---|---|---|
| Runtime stack | Python standard-library server + SQLite + vanilla JS | Multi-service framework and package-heavy SPA | A working, easily explainable end-to-end demo matters more than framework count; no external package installation is required. |
| Persistence | SQLite with durable cases, events, messages, artifacts, and knowledge | Browser-only state or transient chat | Evaluation requires memory across conversations and auditable history. |
| LLM use | Groq OpenAI-compatible chat completion, JSON mode, strict output checks, 12s timeout | Trusting free-form model output for all workflow decisions | Constrained classification/question suggestions with deterministic fallback and explicit policy transitions are easier to evaluate and recover. |
| Agent workflow | Bounded OpenAI-compatible tool-calling loop (`agent.py`), max 4 rounds, default `openai/gpt-oss-120b` | One-shot classification prompt or a heavyweight orchestration framework | The loop is inspectable and provider-swappable while remaining dependency-free; tool permission checks stay in Python. |
| Tool availability | Local knowledge/case search plus a seeded, per-case disposable app sandbox with real API, logs, DB and tests | Pretending synthetic adapters are live integrations | Reproducible local evidence supports bounded repair attempts without production access. |
| Sandbox repair | Patch only a temp copy, run actual tests, retry at most three times, then prepare a review diff or evidence-backed escalation | Editing the ResolveDesk project or fabricating test results | Keep every file change disposable and require human approval for the resulting patch. |
| Approval gates | Human review before patch acceptance or PRD ticket creation | Autonomous production changes | The assignment forbids unauthorized production changes and asks for stakeholder approval. |
| Conflicts | Append stakeholder positions and block approval | Last-write-wins | Contradictory requirements must remain visible until reconciled. |
| Interface | Operations control room with evidence/trail alongside the queue | Generic chat-only UI | Reviewers can inspect decisions, evidence, state, and approval points quickly. |
| Authentication | Configured accounts, PBKDF2 password hashes, opaque server-side sessions, and session-derived role guards | Client-selected roles or trusted request headers | Role checks use the server-side account record; identity headers are ignored. |
| Testing | stdlib unittest and deterministic policy evaluation; reject client-supplied pass/fail | External test framework dependency or fabricated test output | Runs offline. Patched sandbox validation uses the actual app tests; live model quality remains unmeasured without credentials. |
| Product memory | Version PRDs; save attributed human corrections and requester-validated outcomes; flag stale or potentially conflicting sources | Silent model fine-tuning or untraceable memory | Corrections can affect subsequent local retrieval while keeping source and review date visible. |
| Follow-up scheduler | A standard-library local scheduler records idempotent in-app reminders and overdue ticket blockers | External notification service without credentials or consent | The prototype demonstrates durable follow-up state but does not send email or chat messages. |
| Identity | PBKDF2 password hashes, opaque database-backed expiring sessions, and session-derived RBAC | Client-supplied role/user headers or browser role switching | Authorization decisions must be based on server-controlled account state. |
| Observability | Persist model/tool latency, errors, provider-reported tokens, and rate-configured cost per case | Guessing token usage or hardcoding current prices | If the provider omits usage or rates are not configured, the UI reports those values unavailable. |
| Evaluation | Fifty labelled text cases plus optional admin-triggered live classification run | Claiming root-cause or tool safety from text-only classification | Interactive safety and root-cause metrics require separate labelled sandbox evaluations. |

## Known constraints

- The `.git` directory supplied in the folder is empty and read-only in this environment. A portable Git bundle, `RESOLVEDESK_HISTORY.bundle`, was created with staged backend, control-room UI, and documentation/evaluation commits. The working folder itself cannot use ordinary `git status` until the bundle is cloned into a writable repository.
- Local TCP bind is denied by the execution sandbox, so live HTTP/browser verification and screen/video capture were unavailable. API workflow actions, SQLite persistence, Python compilation, and frontend syntax were checked in-process.
- Groq credentials were not present, so the provider path is implemented but was not live-called. Its fallback path and response validation are in code; configure a key to evaluate live output.
- Synthetic sandbox content is illustrative; it does not prove behavior in a real company system.
