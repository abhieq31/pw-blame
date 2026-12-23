"""Aggregate matched rule labels into a blame verdict and confidence level."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pw_blame.parse import Failure
from pw_blame.rules import Aspect, Label


class Verdict(StrEnum):
    """Actionable blame verdict answering: fix the test, or file a bug?"""

    TEST_BROKEN = "TEST_BROKEN"
    APP_DEFECT = "APP_DEFECT"
    FRAMEWORK_LIMIT = "FRAMEWORK_LIMIT"
    EXTERNAL = "EXTERNAL"
    UNKNOWN = "UNKNOWN"


class Confidence(StrEnum):
    """Rule agreement confidence level."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(slots=True)
class Diagnosis:
    """Complete triage output for a single failing or flaky test."""

    failure: Failure
    verdict: Verdict
    primary_aspect: Aspect
    primary_category: str
    confidence: Confidence
    labels: list[Label]
    evidence: str
    suggested_fix: str
    flaky: bool
    llm_explanation: str | None = None


def _aspect_to_verdict(aspect: Aspect) -> Verdict:
    return {
        Aspect.APP_DEFECT: Verdict.APP_DEFECT,
        Aspect.EXTERNAL_FACTORS: Verdict.EXTERNAL,
        Aspect.AUTOMATION_FRAMEWORK: Verdict.FRAMEWORK_LIMIT,
        Aspect.WEB_APP_COMPLEXITY: Verdict.TEST_BROKEN,
        Aspect.TEST_SCRIPT_DESIGN: Verdict.TEST_BROKEN,
        Aspect.UNKNOWN: Verdict.UNKNOWN,
    }[aspect]


def _pick_primary_label(labels: list[Label]) -> Label:
    """Choose the primary label using blame priority and rule weight."""
    by_aspect = {
        Aspect.APP_DEFECT: 1,
        Aspect.EXTERNAL_FACTORS: 2,
        Aspect.AUTOMATION_FRAMEWORK: 3,
        Aspect.WEB_APP_COMPLEXITY: 4,
        Aspect.TEST_SCRIPT_DESIGN: 4,
    }

    def _sort_key(label: Label) -> tuple[int, float, int]:
        priority = by_aspect.get(label.aspect, 5)
        # Only let AUTOMATION_FRAMEWORK outrank TEST/WEB_APP_COMPLEXITY at weight >= 0.9.
        if label.aspect == Aspect.AUTOMATION_FRAMEWORK and label.weight < 0.9:
            priority = 5
        return (priority, -label.weight, -label.signals)

    return min(labels, key=_sort_key)


def _compute_confidence(labels: list[Label], verdict: Verdict) -> Confidence:
    if verdict == Verdict.UNKNOWN or not labels:
        return Confidence.LOW

    supporting_signals = sum(
        label.signals for label in labels if _aspect_to_verdict(label.aspect) == verdict
    )
    competing_high_weight = any(
        _aspect_to_verdict(label.aspect) != verdict
        and label.weight >= 1.0
        and verdict not in {Verdict.APP_DEFECT, Verdict.EXTERNAL}
        for label in labels
    )
    if competing_high_weight:
        return Confidence.LOW
    if supporting_signals >= 2:
        return Confidence.HIGH
    return Confidence.MEDIUM


def classify(failure: Failure, labels: list[Label]) -> Diagnosis:
    """Combine matched labels into a single Diagnosis without inventing guesses."""
    if not labels:
        return Diagnosis(
            failure=failure,
            verdict=Verdict.UNKNOWN,
            primary_aspect=Aspect.UNKNOWN,
            primary_category="Unclassified failure",
            confidence=Confidence.LOW,
            labels=[],
            evidence=failure.error_message.splitlines()[0][:140]
            if failure.error_message
            else "No matching signature",
            suggested_fix="Inspect screenshot, console, and trace manually before assigning blame.",
            flaky=failure.flaky,
        )

    primary = _pick_primary_label(labels)
    verdict = _aspect_to_verdict(primary.aspect)
    confidence = _compute_confidence(labels, verdict)
    return Diagnosis(
        failure=failure,
        verdict=verdict,
        primary_aspect=primary.aspect,
        primary_category=primary.category,
        confidence=confidence,
        labels=labels,
        evidence=primary.evidence,
        suggested_fix=primary.suggested_fix,
        flaky=failure.flaky,
    )
