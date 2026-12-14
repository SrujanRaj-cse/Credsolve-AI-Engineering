"""Deterministic, auditable policy helpers used with or without Groq."""
from __future__ import annotations
import re


def classify_request(text: str, history: list[str] | None = None) -> dict:
    raw = (text or "").strip()
    s = raw.lower()
    # Determine the problem domain before incidental words such as "agent" can
    # steer an after-hours report into product discovery.
    after_hours = any(x in s for x in ("after 7 pm", "after 7pm", "after-hours", "after hours", "calling after"))
    if after_hours and any(x in s for x in ("policy allows", "approved exception", "should be allowed", "no restriction", "not a policy", "policy permits")):
        kind, confidence = "bug", 0.82
        rationale = "New evidence says the active policy permits this call window; revisit the initial configuration hypothesis and reproduce the unexpected block."
    elif after_hours:
        kind, confidence = "configuration", 0.78
        rationale = "A time-window restriction can be a compliance policy or dialer configuration; verify the active rule before treating it as a defect."
    elif any(x in s for x in ("duplicate", "already reported", "same issue", "recurring")) or (history and max([len(set(re.findall(r"[a-z0-9]+", raw.lower())) & set(re.findall(r"[a-z0-9]+", h.lower()))) / max(1, len(set(re.findall(r"[a-z0-9]+", raw.lower())) | set(re.findall(r"[a-z0-9]+", h.lower())))) for h in history] or [0]) >= .72):
        kind, confidence = "duplicate", 0.74
        rationale = "This appears to refer to an existing or recurring request; compare its scope and affected cohort before merging."
    elif any(x in s for x in ("not working", "incorrect", "wrong", "showing", "error", "failed", "slow", "not allowing", "broken", "missing", "not received", "aren't received", "are not received", "doesn't match", "do not match", "don't match", "mismatch", "not matching", "numbers not received", "numbers don't match", "numbers do not match", "numbers not matching")):
        kind, confidence = "bug", 0.76
        rationale = "The report describes unexpected current behavior. Verify expected behavior, scope, timing, and evidence before proposing a fix."
    elif any(x in s for x in ("improve", "need an option", "we need", "add", "new feature", "build", "enable")):
        kind, confidence = "feature", 0.73
        rationale = "This asks for a new capability or outcome. The underlying user problem and success measure still need discovery."
    else:
        kind, confidence = "enhancement", 0.58
        rationale = "This sounds like a change to an existing workflow; confirm the current capability and desired outcome."
    evidence = len(raw) > 110 or bool(history)
    sufficient = evidence and any(word in s for word in ("expected", "actual", "when", "because", "target", "success", "users", "impact"))
    return {"kind": kind, "confidence": confidence, "rationale": rationale, "sufficient_context": sufficient,
            "needs_human_review": confidence < .65, "signals": [w for w in ("numbers", "7 pm", "productivity", "messages", "slow") if w in s]}


def next_question(text: str, answers: list[str]) -> dict:
    s = text.lower()
    history = " ".join(answers).lower()
    if any(w in s for w in ("collection", "dashboard", "numbers")):
        candidates = [
            ("Which date range and metric are incorrect, and what value do you expect versus what the dashboard shows?", ("date", "range", "expected", "value")),
            ("Who is affected, and when did the discrepancy first appear? A sample account or report ID would help reproduce it.", ("affected", "account", "report id", "first appear")),
        ]
    elif any(w in s for w in ("productivity", "agent")):
        candidates = [
            ("Which agent cohort and workflow is losing the most time today, and what evidence shows the bottleneck?", ("cohort", "workflow", "bottleneck", "time")),
            ("What measurable outcome would count as improvement (for example, time saved or contacts handled), and what must not worsen?", ("outcome", "measure", "worsen", "metric")),
        ]
    elif "7 pm" in s or "7pm" in s or "after-hours" in s:
        candidates = [
            ("Is there an approved calling-hours policy for this customer segment, and does the restriction affect all agents or one dialer configuration?", ("policy", "segment", "configuration", "agents")),
        ]
    else:
        candidates = [("What outcome did you expect, what happened instead, and who is affected?", ("expected", "happened", "affected"))]
    for question, keys in candidates:
        if not any(key in history for key in keys):
            return {"text": question, "reason": "This answer distinguishes the likely causes and determines the next investigation step."}
    return {"text": "I have enough to propose the next step. Is there any constraint or recent change I should account for?", "reason": "Core scope and impact have been captured; this checks for a hidden constraint."}


def resolution_after_tests(passed: bool, test_output: str) -> dict:
    if passed:
        return {"status": "awaiting_approval", "resolved": False, "summary": "Sandbox checks passed. The proposed patch is ready for human review; no production change was made."}
    detail = (test_output or "No diagnostic output was returned.").strip()[:500]
    return {"status": "escalated", "resolved": False, "summary": f"Sandbox validation failed ({detail}). The fix is not applied. Revisit the reproduction assumptions and escalate with this evidence."}


def merge_stakeholder_position(existing: list | dict, stakeholder: str, position: str) -> dict:
    state = existing if isinstance(existing, dict) else {"positions": existing or []}
    positions = list(state.get("positions", []))
    if not any(p.get("stakeholder") == stakeholder and p.get("position") == position for p in positions):
        positions.append({"stakeholder": stakeholder[:80], "position": position[:1000]})
    conflicts = len({p["position"].strip().lower() for p in positions}) > 1
    return {"positions": positions, "conflict": conflicts, "approved": not conflicts and bool(positions)}


def reconcile_stakeholder_conflict(existing: dict, resolution: str, actor: str) -> dict:
    state = dict(existing or {})
    if not state.get("conflict"):
        raise ValueError("No open stakeholder conflict exists")
    if len((resolution or "").strip()) < 10:
        raise ValueError("Resolution must explain the agreed scope")
    # Preserve every original position and attach an explicit, attributable reconciliation.
    state["resolution"] = {"text": resolution.strip()[:1000], "approved_by": actor[:80]}
    state["conflict"] = False
    state["approved"] = True
    return state


def make_prd(title: str, description: str, answers: list[str]) -> dict:
    context = " ".join(answers)
    return {"problem": description, "users": "To be confirmed with requester", "outcome": "Define a measurable baseline and target with stakeholders",
            "scope": ["Validate the affected workflow", "Prototype the smallest reversible intervention"],
            "alternatives": ["Process or configuration change", "Guided workflow improvement", "AI-assisted capability (only if discovery supports it)"],
            "acceptance_criteria": ["Target cohort and baseline are documented", "Proposed workflow is validated with representative users", "No regression to existing controls"],
            "success_metrics": ["Time per completed task", "Tasks completed per agent shift", "Quality or compliance guardrail"],
            "open_questions": ["Which cohort and workflow?", "What baseline and target?", "What data and policy constraints apply?"], "decisions": context}
