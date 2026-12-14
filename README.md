# ResolveDesk

**Operations work, tracked from first signal through review.** ResolveDesk is an AI-native intake and resolution control room built for ambiguous internal requests. It asks for context, records evidence and decisions, and gates product tickets on human approval.

## What works

- A larger, multi-screen interface: overview, full-width inbox, dedicated case workspace, knowledge base, and evaluation lab. Mobile navigation and responsive layouts are included.
- Natural-language intake and follow-ups use a bounded Groq tool-calling loop when configured; a deterministic local fallback is labeled degraded when credentials are absent or calls fail.
- Persistent SQLite cases, cross-message context, structured facts with sources, assumptions, open questions, decisions, classification history, tool trace, and per-case provider status.
- Distinction across bug, feature, enhancement, configuration/operations, and duplicate requests; new evidence can revise an earlier classification.
- A local sandbox app with SQLite seed data, read-only API, request logs, policy-driven calling hours, and real tests. Investigation copies it to a case-specific disposable directory; the agent patches only that copy, runs actual tests, retries at most three times, and creates a review diff or evidence-backed escalation.
- Versioned PRDs cover impact, existing capabilities, alternatives, edge cases, open questions, acceptance criteria, and measurable metrics. Agreed decisions carry forward; approval gates one structured ticket per version.
- Tickets track owner, status, blockers, and due date. A local scheduler writes in-app approval, overdue, and validation reminders; no external notifications are sent.
- Human corrections and requester-validated resolutions are saved with source and date for local knowledge retrieval, including outdated and conflict flags.
- Stakeholder positions are preserved; approval pauses when shared subjects have opposing permission language. Case-owner validation requires a manually recorded delivery.
- Login uses PBKDF2 password hashes, opaque server-side sessions, and session-derived RBAC. There is no role selector and `X-Role`/`X-User-ID` are ignored.
- Per-case model/tool telemetry records latency, reported tokens, errors, and cost only when provider rates are configured.
- Evaluation includes 60 labelled cases and an admin-triggered live classification run. Live failures are retained; root-cause and executed-action safety remain unmeasured by that text-only run.

## Run it

Requirements: Python 3.10+; no pip packages required.

```bash
cd /path/to/Credsolve
python3 app.py
```

Configure accounts with the `RESOLVEDESK_USERS` JSON environment variable as described in [SETUP.md](SETUP.md), then open <http://127.0.0.1:8000> and sign in. For local UI testing, `RESOLVEDESK_DEMO_AUTH=1` enables visible test credentials on the login page; never use that mode in production. The database is created at `data/resolvedesk.sqlite3` on first run. Click a scenario tile to load a guided case; each click creates a new case.

For Groq, set the key in your shell (never in source files). The default is `openai/gpt-oss-120b`:

```bash
export GROQ_API_KEY='your-groq-api-key'
export LLM_MODEL='openai/gpt-oss-120b'  # optional; default
python3 app.py
```

The provider is OpenAI-compatible and swappable with `LLM_BASE_URL` and `LLM_API_KEY`; `GROQ_API_KEY` remains supported. Without a key, the local policy engine runs in degraded mode, shown in the UI. Provider calls time out and tool loops are capped at four rounds. `RESOLVEDESK_DB=/path/to/file.sqlite3` changes the database location; `HOST` and `PORT` change the bind address and port.

## Verify

```bash
python3 -m unittest discover -s tests -v
python3 -m evaluation
node --check static/app.js
```

The suite runs without external services. It covers policy decisions and database-backed workflow actions. A live HTTP/browser smoke check could not be run in the current sandbox because local socket binding is denied; run the app command above in your normal terminal to validate the browser experience.

## Project map

- `app.py` — standard-library HTTP server, JSON API, role checks, workflow actions.
- `engine.py` — deterministic classification, question selection, conflict handling, PRD draft, test recovery.
- `agent.py` — bounded tool-calling loop, tool schemas and code-level permission checks, including sandbox repair.
- `sandbox_app/`, `sandbox.py` — seeded local app, real tests, copy/reproduce/patch/run workflow in disposable directories under the system temp folder.
- `llm.py` — earlier structured-classification adapter retained for compatibility; new intake and follow-up flow uses `agent.py`.
- `db.py` — SQLite schema and curated sample knowledge.
- `auth.py` — PBKDF2 account setup and server-side session lifecycle.
- `evaluation.py`, `evaluation_cases.json`, `tests/` — labelled quality suite and workflow tests.
- `static/` — responsive user interface.
- `docs/` — requirement checklist and architecture notes. `RESOLVEDESK_HISTORY.bundle` contains the portable implementation history because the provided `.git` directory is read-only. To inspect it: `git clone RESOLVEDESK_HISTORY.bundle resolvedesk-history`.

## Scope and limitations

Knowledge retrieval and read-only queries use local SQLite databases. Sandbox logs, API calls, code reading, patching, and test execution are available only inside per-case disposable copies. Tickets are local artifacts, and delivery is manually recorded. The local evaluation is deterministic. An admin can optionally start 60 live model classification requests from the evaluation page; without a key, the run is marked skipped. The live text-only run does not measure sandbox root-cause accuracy or whether tool actions are safe. Cost requires explicit provider-rate settings.
