# Assignment requirement checklist and implementation map

Source: `AI Engg Assignment - 2026-27 (1).pdf`, all six pages reviewed.

Status: **Done** means implemented and covered by a local check; **Partial** means a sandboxed/demo implementation or known gap; **Not delivered** means unavailable in this execution environment.

| Status | Assignment requirement | Implementation / evidence |
|---|---|---|
| Partial | Understand intent, missing information, contextual follow-ups, previous answers, no redundant questions, sufficient context | Rule-based question selection and message history; model-assisted follow-up is bounded and not a general agent loop |
| Partial | Challenge assumptions and ambiguity | Contextual questions distinguish policy, cause, impact, and outcome; not a general adversarial interviewer |
| Done | Classify bug, new feature, enhancement, configuration/operations, duplicate | `engine.py`; intake decision events |
| Done | Explain classification and revisit with evidence | Rationale/confidence in case and trail; after-hours evidence can revise config to bug |
| Partial | Expected/actual behavior, business/technical context | Intake follow-up and synthetic sandbox investigation |
| Partial | Reproduce and inspect logs, APIs, database records, and source code through authorized integrations | Synthetic read-only tool adapters; no real integrations or source repo target provided |
| Partial | Identify root cause; propose/implement fix where permitted | Sandbox hypothesis/diff; approval-gated local review packet; no production or repository write |
| Partial | Run tests; create review artifact; escalate failures with evidence | Test outcomes are still simulated by the action request; no patched sandbox file is executed |
| Done | Never make unauthorized production changes; no ticket as default | No production deployment path; tickets gated by approved PRD |
| Partial | Product discovery, affected users, impact, capabilities/dependencies, alternatives, edge cases | Structured living PRD with explicit unknowns, alternatives, metrics, and criteria |
| Partial | Evolving PRD, acceptance criteria, measurable metrics, stakeholder approval, tickets | Deterministic PRD draft and approval gate; ticket artifact creation is idempotent |
| Partial | Track statuses, blockers, missing info, approvals, requester progress, reopen failed outcomes, audit | Status transitions and audit trail; requester can validate/reopen, but identity is demo role selection |
| Partial | Historical bugs/docs/PRDs/business rules, duplicate or recurring issues, feedback, conflicting/outdated knowledge | Seeded sample knowledge and similar-description duplicate signal; no production knowledge connectors or outdated-source freshness workflow |
| Partial | Cross-conversation context, dynamic decisions, tool calling/task execution, persistent state | SQLite persistence and synthetic action adapters; no autonomous tool-calling agent loop |
| Partial | Human review, RBAC, observability, failure recovery, AI evaluation, latency/cost awareness | Role header guards, logs, events, fallback, bounded timeout, local eval; auth/token accounting not production-grade |
| Done | Ambiguous collection dashboard bug | Demo `ambiguous-bug`; evidence and investigation |
| Done | Ambiguous agent productivity requirement | Demo `ambiguous-requirement`; PRD discovery |
| Done | After-hours restriction classification | Demo `after-hours`; policy-first classification and evidence-driven revision |
| Done | Conflicting stakeholder requirements | Demo `conflict`; preserved positions, blocked approval, explicit recorded reconciliation |
| Partial | Failed autonomous resolution | Demo `failed-fix`; test failure is simulated and escalated with evidence |
| Partial | Working deployable application and complete source | Ready-to-run local server/UI/SQLite; live browser check blocked by sandbox socket restriction |
| Done | Meaningful commit history | `RESOLVEDESK_HISTORY.bundle` includes the staged implementation and documentation commits; clone it into a writable checkout to continue normal Git work |
| Partial | Application sandbox | Synthetic adapters and local review/ticket artifacts; no real service integration |
| Done | AI evaluation framework and test cases/results | `evaluation.py`, `EVALUATION.md`, unittest suite |
| Done | Setup and architecture docs | README, SETUP, ARCHITECTURE, API docs |
| Not delivered | Short demonstration video | Recording unavailable in this execution environment; `DEMO_SCRIPT.md` is ready |
| Done | Known limitations and unresolved problems | README, DECISION_LOG, EVALUATION |
