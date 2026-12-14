# Decision log

| Decision | Chosen | Considered / rejected | Reason |
|---|---|---|---|
| Runtime stack | Python standard-library server + SQLite + vanilla JS | Multi-service framework and package-heavy SPA | A working, easily explainable end-to-end demo matters more than framework count; no external package installation is required. |
| Persistence | SQLite with durable cases, events, messages, artifacts, and knowledge | Browser-only state or transient chat | Evaluation requires memory across conversations and auditable history. |
| LLM use | Groq OpenAI-compatible chat completion, JSON mode, strict output checks, 12s timeout | Trusting free-form model output for all workflow decisions | Constrained classification/question suggestions with deterministic fallback and explicit policy transitions are easier to evaluate and recover. |
| Bug integrations | Synthetic sandbox adapters and local review packet | Pretend access to production logs/repos or a real Git provider | No organization credentials or repository integration were supplied; never imply production access. |
| Approval gates | Human review before patch acceptance or PRD ticket creation | Autonomous production changes | The assignment forbids unauthorized production changes and asks for stakeholder approval. |
| Conflicts | Append stakeholder positions and block approval | Last-write-wins | Contradictory requirements must remain visible until reconciled. |
| Interface | Operations control room with evidence/trail alongside the queue | Generic chat-only UI | Reviewers can inspect decisions, evidence, state, and approval points quickly. |
| Authentication | Demonstration role selector with server-side action guards | No role checks or unconfigured external identity integration | Shows role-based behavior without pretending to be production identity management. |
| Testing | stdlib unittest and deterministic scenario evaluation | External test framework dependency | Runs offline and covers core decision/safety properties. |

## Known constraints

- The `.git` directory supplied in the folder is empty and read-only in this environment. A portable Git bundle, `RESOLVEDESK_HISTORY.bundle`, was created with staged backend, control-room UI, and documentation/evaluation commits. The working folder itself cannot use ordinary `git status` until the bundle is cloned into a writable repository.
- Local TCP bind is denied by the execution sandbox, so live HTTP/browser verification and screen/video capture were unavailable. API workflow actions, SQLite persistence, Python compilation, and frontend syntax were checked in-process.
- Groq credentials were not present, so the provider path is implemented but was not live-called. Its fallback path and response validation are in code; configure a key to evaluate live output.
- Synthetic sandbox content is illustrative; it does not prove behavior in a real company system.
