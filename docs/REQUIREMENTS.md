# Assignment requirement checklist and implementation map

Source: `AI Engg Assignment - 2026-27 (1).pdf`, all six pages reviewed.

Status: **Done** means implemented and covered by a local check; **Partial** means a sandboxed/demo implementation or known gap; **Not delivered** means unavailable in this execution environment.

| Status | Assignment requirement | Implementation / evidence |
|---|---|---|
| Partial | Understand intent, missing information, contextual follow-ups, previous answers, no redundant questions, sufficient context | Rule-based question selection and message history; model-assisted follow-up is bounded and not a general agent loop |
| Partial | Challenge assumptions and ambiguity | Contextual questions distinguish policy, cause, impact, and outcome; not a general adversarial interviewer |
| Done | Classify bug, new feature, enhancement, configuration/operations, duplicate | `engine.py`; intake decision events |
| Done | Explain classification and revisit with evidence | Rationale/confidence in case and trail; after-hours evidence can revise config to bug |
| Partial | Expected/actual behavior, business/technical context | Intake follow-up and seeded local sandbox evidence; no organization connector |
| Done | Reproduce and inspect logs, APIs, database records, and source code through authorized integrations | `sandbox_app/`, `sandbox.py`, and tool allowlists; reads/writes are confined to a disposable per-case copy |
| Partial | Identify root cause; propose/implement fix where permitted | Bounded live-model repair loop is implemented and mock-tested; no configured live provider key was available for an actual model repair run |
| Partial | Run tests; create review artifact; escalate failures with evidence | Real sandbox unittest subprocess, three-attempt cap, diff/PR description and escalation; live-model outcome requires provider credentials |
| Done | Never make unauthorized production changes; no ticket as default | No production deployment path; tickets gated by approved PRD |
| Partial | Product discovery, affected users, impact, capabilities/dependencies, alternatives, edge cases | Structured living PRD with explicit unknowns, alternatives, metrics, and criteria |
| Partial | Evolving PRD, acceptance criteria, measurable metrics, stakeholder approval, tickets | Versioned PRD snapshots preserve decisions; approval creates one structured ticket per version, with owner, blockers, status, and due date |
| Partial | Track statuses, blockers, missing info, approvals, requester progress, reopen failed outcomes, audit | Owner-only outcome validation after recorded delivery; account login, server-side sessions, and role guards; external follow-up delivery is not connected |
| Partial | Historical bugs/docs/PRDs/business rules, duplicate or recurring issues, feedback, conflicting/outdated knowledge | Human corrections and requester-validated outcomes are source-attributed knowledge; local retrieval flags entries older than 180 days and potential conflicts. No organizational knowledge connectors or learned model weights. |
| Partial | Scheduler follows up on approvals, ticket due dates, delivery validation, and failed validation | A local 60-second scheduler writes idempotent in-app reminders/events and marks overdue tickets blocked; it sends no external notifications. Requester validation can reopen a failed outcome. |
| Partial | Cross-conversation context, dynamic decisions, tool calling/task execution, persistent state | SQLite structured case state and bounded tool-calling loops; live model behavior requires credentials |
| Partial | Human review, RBAC, observability, failure recovery, AI evaluation, latency/cost awareness | PBKDF2 passwords, server-side expiring sessions, session-derived RBAC, per-case model/tool telemetry, and 60 labelled cases; live eval is opt-in and requires credentials; root-cause and executed-action safety remain unmeasured |
| Partial | Ambiguous collection dashboard bug | Reproduced in sandbox and tested; live-model patch behavior not verified without provider credentials |
| Done | Ambiguous agent productivity requirement | Demo `ambiguous-requirement`; PRD discovery |
| Done | After-hours restriction classification | Demo `after-hours`; policy-first classification and evidence-driven revision |
| Partial | Conflicting stakeholder requirements | Human positions are preserved and opposing permission language blocks approval; no positions are pre-seeded by the demo button |
| Partial | Failed autonomous resolution | Failed sandbox tests preserve attempts/output and escalate; live-model retries were not exercised against a live provider |
| Partial | Working deployable application and complete source | Ready-to-run local server/UI/SQLite; live browser check blocked by sandbox socket restriction |
| Not delivered | Meaningful commit history | Git history and delivery setup are outside this implementation phase |
| Done | Application sandbox | Seeded SQLite/API/logs/tests; disposable copy per case; patch allowlist and subprocess tests |
| Done | AI evaluation framework and test cases/results | `evaluation.py`, `EVALUATION.md`, unittest suite |
| Done | Setup and architecture docs | README, SETUP, ARCHITECTURE, API docs |
| Not delivered | Short demonstration video | Recording unavailable in this execution environment; `DEMO_SCRIPT.md` is ready |
| Done | Known limitations and unresolved problems | README, DECISION_LOG, EVALUATION |
