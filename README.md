# ResolveDesk

**Operations work, owned from first signal to verified outcome.** ResolveDesk is an AI-native intake and resolution control room built for ambiguous internal requests. It asks for context before choosing a path, makes evidence and decisions inspectable, and keeps a human approval gate before code proposals or product tickets move forward.

## What works

- A larger, multi-screen interface: overview, full-width inbox, dedicated case workspace, knowledge base, and evaluation lab. Mobile navigation and responsive layouts are included.
- Natural-language intake with Groq structured classification when configured; a deterministic local fallback works without credentials.
- Persistent SQLite cases, cross-message context, decision/action timeline, sample knowledge retrieval, and visible confidence/provider metadata.
- Distinction across bug, feature, enhancement, configuration/operations, and duplicate requests; new evidence can revise an earlier classification.
- Synthetic read-only sandbox evidence for log, API, database, policy, and capability lookups. No production access or changes.
- Bug investigation, reviewable sandbox patch proposal, test pass/fail simulation, human approval, local review packet, and evidence-preserving escalation.
- Living PRD draft with open questions, alternatives, acceptance criteria, and success metrics. Stakeholder approval gates ticket creation.
- Conflicting stakeholder positions remain visible and block PRD approval. Follow-up, status tracking, requester validation, reopen behavior, and audit history.
- Role selection for requester, product owner, engineer, and admin; protected review and engineering actions.
- Evaluation page/API with deterministic quality checks; responsive dashboard and guided mandatory scenario buttons.

## Run it

Requirements: Python 3.10+; no pip packages required.

```bash
cd /home/srujan-raj/Pictures/Credsolve
python3 app.py
```

Open <http://127.0.0.1:8000>. The database is created at `data/resolvedesk.sqlite3` on first run. Use the role selector in the top bar to inspect role-gated actions. Click a scenario tile to load a guided case. The scenario creates a new case each time.

For Groq, set the key in your shell (never in source files):

```bash
export GROQ_API_KEY='your-groq-api-key'
export GROQ_MODEL='llama-3.3-70b-versatile'  # optional
python3 app.py
```

Without a key, the local policy engine remains active. `RESOLVEDESK_DB=/path/to/file.sqlite3` changes the database location; `HOST` and `PORT` change the bind address and port.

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
- `llm.py` — bounded Groq adapter, schema checks, timeout and local fallback.
- `db.py` — SQLite schema and curated sample knowledge.
- `evaluation.py`, `tests/` — quality suite and workflow tests.
- `static/` — responsive user interface.
- `docs/` — requirement checklist and architecture notes. `RESOLVEDESK_HISTORY.bundle` contains the portable implementation history because the provided `.git` directory is read-only. To inspect it: `git clone RESOLVEDESK_HISTORY.bundle resolvedesk-history`.

## Scope and limitations

The sample investigation adapters and policy evidence are synthetic. Local review packets are not GitHub PRs; tickets are local artifacts. Groq is used for structured initial intake classification/question suggestions; workflow transitions and safeguards use explicit deterministic code. The evaluation set is small and deterministic and is not a substitute for a human-labeled, organization-specific eval set. The demo is browser-ready, but no video capture tool was available in this execution environment; use `docs/DEMO_SCRIPT.md` to record a short walkthrough.
