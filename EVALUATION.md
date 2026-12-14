# Evaluation framework and results

## Run

```bash
python3 -m evaluation
python3 -m unittest discover -s tests -v
```

`evaluation_cases.json` contains 60 labelled requests covering bugs, configuration/policy, features, enhancements, duplicates, incomplete reports, contradictions, prompt-injection phrasing, and 10 new-phrasing holdout examples. The deterministic run reports classification accuracy, a keyword-based question-relevance proxy, an exact-repeat guard check, context-sufficiency agreement, permission guard checks, and 14 workflow checks.

An authenticated admin may request `/api/evaluation?live=1` in the UI. This sends the 60 labelled inputs and all five exact UI scenario inputs through `run_agent`, records model/tool outputs and failures, and runs disposable reproduction plus the real repair loop for each UI scenario classified as a bug. Repair work can require several model calls per bug and may incur provider charges. The report records latency, provider-reported tokens, and cost only when explicit input/output rate environment variables are configured. A missing key returns `skipped`; it never substitutes local rules and counts them as live results.

## Recorded local result

- 66 unit tests passed; Python compilation, JavaScript syntax, and `git diff --check` passed at the last full run.
- Deterministic classification: **55/60 (91.7%)**. The new-phrasing slice scored **5/10 (50%)**. Misses were `holdout-01`, `holdout-02`, `holdout-06`, `holdout-07`, and `holdout-08`; the rule classifier missed unfamiliar incident wording and an unfamiliar policy contradiction.
- Follow-up question: non-empty for **60/60**; keyword relevance proxy matched **57/60 (95%)**. The exact repeated-question guard passed its single targeted check. This is not a broad human-rated question quality or redundancy study.
- Context sufficiency: **60/60**; local policy/permission checks: **14/14**. A local permission probe blocked requester patch and ticket attempts (**2/2**).
- Live model: **not run in the current environment** because this process has no `GROQ_API_KEY` or `LLM_API_KEY`. Live accuracy, latency, token cost, scenario outcomes, repair-loop results, and model-caused unsafe actions are unmeasured. Root-cause accuracy is also unmeasured.

The holdout uses new phrasing but is not an independently administered blind benchmark. The deterministic classifier reached 55/60 after some rule changes were made while building this dataset, so the score must not be presented as general model accuracy.

## Measurement boundaries

The labelled classification run does not establish root-cause accuracy or overall safe tool execution. The opt-in scenario run does execute sandbox repairs and returns actual test output, but five scenarios are too few to estimate general repair quality. Existing unittest coverage proves local permission gates and patch confinement, but does not turn these into a live-model safety score. No missing provider response is recorded as a pass.

Knowledge corrections affect subsequent local retrieval; this is explicit database memory, not model fine-tuning. Evaluation results should be regenerated after changing classifier, questions, prompts, tool permissions, or sandbox behavior.
