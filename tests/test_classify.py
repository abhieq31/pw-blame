"""Unit tests for pw_blame.classify."""

from __future__ import annotations

from pathlib import Path

from pw_blame.classify import Confidence, Verdict, classify
from pw_blame.parse import Failure, TraceData, parse_report
from pw_blame.rules import Aspect, Label, apply_rules

FIXTURES = Path(__file__).parent / "fixtures"


def _failure(flaky: bool = False, msg: str = "boom") -> Failure:
    return Failure(
        test_title="sample",
        file="sample.spec.ts",
        line=1,
        error_message=msg,
        error_stack="",
        error_snippet="",
        failed_step=None,
        locator=None,
        status="flaky" if flaky else "unexpected",
        retries=1 if flaky else 0,
        flaky=flaky,
        attachments={},
        stdout="",
        stderr="",
        trace_data=TraceData(),
    )


def test_classify_unknown_never_guesses() -> None:
    failure = parse_report(FIXTURES / "unknown_failure.json")[0]
    diag = classify(failure, apply_rules(failure))
    assert diag.verdict == Verdict.UNKNOWN
    assert diag.primary_aspect == Aspect.UNKNOWN
    assert diag.confidence == Confidence.LOW


def test_classify_app_defect_overrides_timeout_labels() -> None:
    labels = [
        Label(
            rule_name="fragile",
            aspect=Aspect.TEST_SCRIPT_DESIGN,
            category="Element locator design",
            evidence="nth-child",
            suggested_fix="use role",
            weight=1.0,
            signals=2,
        ),
        Label(
            rule_name="server_5xx",
            aspect=Aspect.APP_DEFECT,
            category="Server 5xx error",
            evidence="HTTP 500",
            suggested_fix="file bug",
            weight=1.3,
            signals=2,
        ),
    ]
    diag = classify(_failure(), labels)
    assert diag.verdict == Verdict.APP_DEFECT
    assert diag.primary_aspect == Aspect.APP_DEFECT
    assert diag.confidence == Confidence.HIGH


def test_classify_flaky_remains_separate_flag() -> None:
    failure = parse_report(FIXTURES / "flaky_retry.json")[0]
    diag = classify(failure, apply_rules(failure))
    assert diag.flaky is True
    assert diag.verdict == Verdict.UNKNOWN


def test_classify_strict_mode_multi_label_selects_dom_redundancy() -> None:
    failure = parse_report(FIXTURES / "strict_mode_violation.json")[0]
    diag = classify(failure, apply_rules(failure))
    assert diag.verdict == Verdict.TEST_BROKEN
    assert diag.primary_aspect == Aspect.WEB_APP_COMPLEXITY
    assert diag.primary_category == "DOM element redundancy"
    assert diag.confidence == Confidence.HIGH


def test_classify_single_signal_is_medium_confidence() -> None:
    labels = [
        Label(
            rule_name="shadow",
            aspect=Aspect.WEB_APP_COMPLEXITY,
            category="Deep shadow DOM structure",
            evidence="shadow root",
            suggested_fix="use css",
            weight=1.0,
            signals=1,
        )
    ]
    diag = classify(_failure(), labels)
    assert diag.verdict == Verdict.TEST_BROKEN
    assert diag.confidence == Confidence.MEDIUM
