"""Deterministic recommendation rules over collected evidence.

Rules are software recommendation categories, not certified maintenance or
safety classifications. The engine never approves anything and never claims a
machine is healthy: absence of evidence yields a data-review category.
"""

from __future__ import annotations

from dataclasses import dataclass

from .evidence import MachineEvidence

RULE_VERSION = "1.0"

INSECURE_INSPECTION_ACTION = (
    "Request a human inspection and consult the official machine manual. "
    "No verified maintenance procedure was found in the uploaded documentation."
)


@dataclass(frozen=True)
class Rule:
    rule_id: str
    description: str
    category: str
    priority: str
    limitations: str


RULES: dict[str, Rule] = {
    "R001": Rule(
        "R001",
        "Insufficient data: no sensor readings recorded for the machine.",
        "DATA_REVIEW_REQUIRED",
        "LOW",
        "Cannot assess the machine; missing data is not evidence of health.",
    ),
    "R002": Rule(
        "R002",
        "Stale data: the newest reading is older than the freshness window (1 h).",
        "DATA_REVIEW_REQUIRED",
        "LOW",
        "Evidence may not reflect the current machine state.",
    ),
    "R003": Rule(
        "R003",
        "Sentinel reports an anomaly with WARNING severity.",
        "INVESTIGATE_ANOMALY",
        "MEDIUM",
        "Anomaly is unusual behaviour versus simulated NORMAL data, not a confirmed fault.",
    ),
    "R004": Rule(
        "R004",
        "Sentinel reports an anomaly with CRITICAL severity.",
        "HUMAN_INSPECTION_RECOMMENDED",
        "HIGH",
        "Severity is a statistical escalation category, not a certified safety level.",
    ),
    "R005": Rule(
        "R005",
        "Failure model predicts failure (probability above the model's decision threshold).",
        "REVIEW_FAILURE_PREDICTION",
        "MEDIUM",
        "A prediction is not a confirmed failure; the classifier is trained on synthetic AI4I data.",
    ),
    "R006": Rule(
        "R006",
        "An anomaly or positive prediction exists but no maintenance documentation was retrieved.",
        "DOCUMENTATION_REVIEW_REQUIRED",
        "MEDIUM",
        "No verified procedure is available; do not improvise instructions.",
    ),
    "R007": Rule(
        "R007",
        "Tool-wear channel shows a sustained rising trend.",
        "MONITOR_MACHINE",
        "LOW",
        "Descriptive trend only; no certified wear limit is assumed.",
    ),
    "R008": Rule(
        "R008",
        "Evidence is complete and no rule triggered.",
        "MONITOR_MACHINE",
        "LOW",
        "Absence of flags within recorded data is not proof of health.",
    ),
}


@dataclass
class RecommendationDraft:
    category: str
    priority: str
    rule_ids: list[str]
    title: str
    description: str
    proposed_action: str
    limitations: str


def evaluate(evidence: MachineEvidence) -> RecommendationDraft:
    """Apply the documented rules in priority order and group related evidence."""
    triggered: list[tuple[str, str]] = []  # (rule_id, evidence note)
    anomaly = evidence.latest_anomaly
    prediction = evidence.latest_prediction
    has_documents = bool(evidence.documents)

    if not evidence.readings:
        triggered.append(("R001", "no readings stored"))
    elif evidence.stale:
        triggered.append(("R002", "latest reading is older than one hour"))

    if anomaly is not None and anomaly.anomaly_detected:
        if anomaly.severity == "CRITICAL":
            triggered.append(("R004", f"anomaly score {anomaly.anomaly_score:.4f} (CRITICAL)"))
        else:
            triggered.append(("R003", f"anomaly score {anomaly.anomaly_score:.4f} ({anomaly.severity})"))

    prediction_positive = (
        prediction is not None and prediction.prediction == 1
    )
    if prediction_positive:
        triggered.append(
            ("R005", f"p={prediction.failure_probability:.4f} > threshold {prediction.decision_threshold:.4f}")
        )

    if (anomaly is not None and anomaly.anomaly_detected or prediction_positive) and not has_documents:
        triggered.append(("R006", "no maintenance documentation retrieved"))

    wear_trend = evidence.trends.get("tool_wear_min")
    if wear_trend and wear_trend["direction"] == "RISING":
        triggered.append(("R007", f"tool wear {wear_trend['first']} -> {wear_trend['last']} min"))

    if not triggered:
        triggered.append(
            ("R008", "no anomaly, no positive prediction" if evidence.readings else "no evidence available")
        )

    rule_ids = [rule_id for rule_id, _ in triggered]
    primary = next(
        (rule_id for rule_id in ("R004", "R005", "R003", "R006", "R001", "R002", "R007", "R008") if rule_id in rule_ids),
        "R008",
    )
    category = RULES[primary].category
    priorities = [RULES[rule_id].priority for rule_id in rule_ids]
    priority = next((level for level in ("HIGH", "MEDIUM", "LOW") if level in priorities), "LOW")

    notes = "; ".join(note for _, note in triggered)
    document_action = (
        "Review the cited maintenance document excerpt(s) before acting."
        if has_documents
        else INSECURE_INSPECTION_ACTION
    )
    if category == "MONITOR_MACHINE":
        proposed = "Continue monitoring; keep the simulator or data feed running to collect more readings."
    else:
        proposed = f"{_CATEGORY_ACTION[category]} {document_action}"

    return RecommendationDraft(
        category=category,
        priority=priority,
        rule_ids=rule_ids,
        title=_CATEGORY_TITLES[category],
        description=f"{evidence.machine_id}: {notes}.",
        proposed_action=proposed,
        limitations=RULES[primary].limitations,
    )


_CATEGORY_TITLES = {
    "DATA_REVIEW_REQUIRED": "Data review required before assessment",
    "INVESTIGATE_ANOMALY": "Investigate Sentinel anomaly",
    "HUMAN_INSPECTION_RECOMMENDED": "Human inspection recommended (critical anomaly)",
    "REVIEW_FAILURE_PREDICTION": "Review positive failure prediction",
    "DOCUMENTATION_REVIEW_REQUIRED": "Maintenance documentation review required",
    "MONITOR_MACHINE": "Monitor machine",
}

_CATEGORY_ACTION = {
    "DATA_REVIEW_REQUIRED": "Check the data pipeline (simulator or feed) and re-run the assessment once fresh readings exist.",
    "INVESTIGATE_ANOMALY": "Inspect the affected sensor channels flagged by Sentinel.",
    "HUMAN_INSPECTION_RECOMMENDED": "Have an operator inspect the machine before continued operation.",
    "REVIEW_FAILURE_PREDICTION": "Review the failure-model inputs and confirm with an operator.",
    "DOCUMENTATION_REVIEW_REQUIRED": "Locate the official manual for this equipment and review the relevant section.",
    "MONITOR_MACHINE": "No action required now.",
}
