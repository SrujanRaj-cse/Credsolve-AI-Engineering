# 4-minute evaluation walkthrough

## Start

Run `python3 app.py`; open `http://127.0.0.1:8000`. Show the Local policy engine status (or Groq connected if configured) and explain that all cases persist in SQLite. Pick Engineer in the role selector when demonstrating engineering actions.

## Scenario 1 — ambiguous collection bug (45 sec)

Click **“The numbers don’t add up.”** Read the contextual question about date range and expected/actual values. Click **Run investigation**. Point to synthetic ledger/log/API evidence, memory citations, and the explicit no-production-access boundary. Click **Draft sandbox patch**, inspect the diff artifact, then **Run tests (simulate failure)**. Show expected 104 versus actual 99 and the escalation in the decision trail.

## Scenario 2 — productivity requirement (45 sec)

Load **“Make our agents better.”** Explain why the agent asks about affected workflow and measurable outcome instead of assuming automation is the solution. Select Product owner, draft the living PRD, and review its alternatives, open questions, acceptance criteria, and success metrics. Approve it; show the ticket created only after approval.

## Scenario 3 — classification revision (35 sec)

Load **“Calls stop after 7 PM.”** Start at configuration/policy investigation. Add context: “Our approved policy allows this segment until 9 PM.” Show the revised bug classification and its explanation in the decision trail.

## Scenario 4 — contradictory stakeholders (35 sec)

Load **“Exports: yes or no?”** Show preserved Operations and Compliance positions and the approval pause. The PRD approval action must remain blocked while the conflict is unresolved.

## Scenario 5 — failed resolution (30 sec)

Load **“The patch didn’t pass.”** Run the simulated failing tests. Show that the record escalates with test output, keeps the patch/evidence, and does not claim resolution. Explain that only a sandbox review packet can be approved; no production change is available.

## Close (20 sec)

Open Evaluations (`GET /api/evaluation` or use the test command) and explain the deterministic suite, its limits, and how to add labeled company-specific eval cases. Show the docs and setup instructions.
