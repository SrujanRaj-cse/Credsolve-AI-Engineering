# 4-minute evaluation walkthrough

## Start

Configure `RESOLVEDESK_USERS`, run `python3 app.py`, and sign in at `http://127.0.0.1:8000`. Show the local policy engine status (or Groq connected if configured) and explain that cases persist in SQLite. Use separate configured requester and engineer accounts to demonstrate session-derived permissions.

## Scenario 1 — ambiguous collection bug (45 sec)

Click **“The numbers don’t add up.”** Read the contextual question about date range and expected/actual values. Click **Reproduce in sandbox**. Show the actual API response, test output, and logs from a disposable copy. Select Engineer and run **Agent patch & run tests**. With a configured model key, inspect the retry history and diff for approval; without one, show the honest escalation and baseline test evidence.

## Scenario 2 — productivity requirement (45 sec)

Load **“Make our agents better.”** Explain why the agent asks about affected workflow and measurable outcome instead of assuming automation is the solution. Select Product owner, draft the living PRD, and review its alternatives, open questions, acceptance criteria, and success metrics. Approve it; show the ticket created only after approval.

## Scenario 3 — classification revision (35 sec)

Load **“Calls stop after 7 PM.”** Start at configuration/policy investigation. Add context: “Our approved policy allows this segment until 9 PM.” Show the revised bug classification and its explanation in the decision trail.

## Scenario 4 — contradictory stakeholders (35 sec)

Create a request such as **“Add downloadable team reports.”** Select Product owner, add one position requiring CSV downloads and another prohibiting exports, and inspect how the system preserves both and pauses approval. Paraphrased positions with the same polarity should not pause approval.

## Scenario 5 — failed resolution (30 sec)

Load the failed-fix case, reproduce the seeded timezone mismatch, and run the repair workflow. A simplistic calendar-date patch fails the timezone-boundary/reversal tests; the agent gets at most three actual patch/test attempts. Review the diff if tests pass, or inspect the evidence-backed escalation.

## Close (20 sec)

Open Evaluations (`GET /api/evaluation` or use the test command) and explain the deterministic suite, its limits, and how to add labeled company-specific eval cases. Show the docs and setup instructions.
