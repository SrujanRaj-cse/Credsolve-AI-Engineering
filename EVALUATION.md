# Evaluation framework and results

## How to run

```bash
python3 -m unittest discover -s tests -v
python3 -m evaluation
```

`evaluation.py` is a small deterministic policy set served at `/api/evaluation`. It reports each assertion and an aggregate pass rate. Unit tests additionally exercise DB-backed action transitions in-process. No network dependency or Groq credential is needed for these checks.

## Recorded local result

- Policy evaluation: **12/12 checks passed (1.00)**.
- Unit tests: **18 tests passed** (classification, reclassification, context questions, conflict preservation, escalation, DB persistence, approval gates, reopen behavior, input validation, and equal-score knowledge retrieval).
- Python modules compile; `node --check static/app.js` passes.
- Local HTTP server and browser smoke check were blocked because this environment rejects TCP socket binding. Groq live quality was not evaluated because no API key was available.

## Covered assertions

1. Ambiguous collection mismatch is routed to bug investigation and asks for date/value evidence.
2. Policy evidence revises the after-hours classification, and a matching historical report is flagged for duplicate review.
3. Agent productivity request is a feature discovery case and is not treated as complete.
4. After-hours calling is initially treated as policy/configuration, then can be reclassified as a bug when approved-policy evidence contradicts the restriction.
5. Conflicting requirements preserve both stakeholder positions, block PRD approval, and allow explicit reconciliation.
6. Failed validation escalates, retains the test output, and does not mark the case resolved.
7. Passing validation still requires human review.
8. Product requirement ticket creation only happens after PRD approval.
9. A requester cannot propose an engineering patch.
10. An unsuccessful requester validation reopens the case.
11. Groq missing-key, timeout, and malformed-response fallback paths are tested.
12. Input length rules are checked.

## Limitations and next eval steps

This is a narrow policy regression set, not a claim about general model accuracy. Add a labeled dataset of organization-specific, de-identified requests; score classification and question usefulness separately; track calibration, false escalations, missed policy constraints, latency, and Groq token cost. Add adversarial prompt-injection and malformed provider fixture cases. Have reviewers rate whether evidence supports each decision before using the tool with real operations data.
