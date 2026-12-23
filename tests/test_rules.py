"""Unit tests for pw_blame.rules using fixture JSON reports and TraceData."""

from __future__ import annotations

from pathlib import Path

from pw_blame.parse import Failure, NetworkError, PageError, TraceData, parse_report
from pw_blame.rules import Aspect, apply_rules, rule_incidental_gui_update

FIXTURES = Path(__file__).parent / "fixtures"


def _make_failure(**overrides: object) -> Failure:
    defaults: dict[str, object] = {
        "test_title": "sample",
        "file": "sample.spec.ts",
        "line": 1,
        "error_message": "",
        "error_stack": "",
        "error_snippet": "",
        "failed_step": None,
        "locator": None,
        "status": "unexpected",
        "retries": 0,
        "flaky": False,
        "attachments": {},
        "stdout": "",
        "stderr": "",
        "trace_data": TraceData(),
    }
    defaults.update(overrides)
    return Failure(**defaults)  # type: ignore[arg-type]


def test_strict_mode_fixture_emits_multi_label() -> None:
    failure = parse_report(FIXTURES / "strict_mode_violation.json")[0]
    labels = apply_rules(failure)
    pairs = {(label.aspect, label.category) for label in labels}
    assert (Aspect.WEB_APP_COMPLEXITY, "DOM element redundancy") in pairs
    assert (Aspect.TEST_SCRIPT_DESIGN, "Element locator design") in pairs


def test_app_defects_fixture() -> None:
    failures = {f.test_title: f for f in parse_report(FIXTURES / "app_defects.json")}

    labels_5xx = apply_rules(failures["submits order with backend failure"])
    assert labels_5xx[0].aspect == Aspect.APP_DEFECT
    assert labels_5xx[0].category == "Server 5xx error"
    assert "503" in labels_5xx[0].evidence

    labels_pe = apply_rules(failures["handles uncaught runtime exception"])
    assert labels_pe[0].aspect == Aspect.APP_DEFECT
    assert labels_pe[0].category == "Uncaught page error"

    labels_biz = apply_rules(failures["computes invoice total"])
    assert labels_biz[0].aspect == Aspect.APP_DEFECT
    assert labels_biz[0].category == "Wrong business result"
    assert "$35.00" in labels_biz[0].evidence


def test_trace_driven_5xx_and_pageerror() -> None:
    f_5xx = _make_failure(
        error_message='Expected substring: "done"\nReceived string: "failed"',
        trace_data=TraceData(
            network_5xx=[NetworkError(url="http://localhost/api/pay", status=500, method="POST")]
        ),
    )
    labels = apply_rules(f_5xx)
    assert labels[0].aspect == Aspect.APP_DEFECT
    assert labels[0].signals == 2
    assert "500" in labels[0].evidence

    f_pe = _make_failure(
        error_message='Expected: "Applied"\nReceived: ""',
        trace_data=TraceData(
            page_errors=[PageError(message="Cannot read properties of undefined", name="TypeError")]
        ),
    )
    labels_pe = apply_rules(f_pe)
    assert labels_pe[0].aspect == Aspect.APP_DEFECT
    assert labels_pe[0].category == "Uncaught page error"
    assert "TypeError" in labels_pe[0].evidence


def test_interaction_errors_fixture() -> None:
    failures = {f.test_title: f for f in parse_report(FIXTURES / "interaction_errors.json")}

    cookie = apply_rules(failures["clicks button covered by cookie modal"])
    assert (cookie[0].aspect, cookie[0].category) == (
        Aspect.EXTERNAL_FACTORS,
        "Application-native dynamic pop-ups",
    )

    ad = apply_rules(failures["clicks button covered by third party ad"])
    assert (ad[0].aspect, ad[0].category) == (Aspect.EXTERNAL_FACTORS, "Third-party content")

    generic = apply_rules(failures["clicks button covered by generic div"])
    assert (generic[0].aspect, generic[0].category) == (
        Aspect.AUTOMATION_FRAMEWORK,
        "Framework wait behavior",
    )

    viewport = apply_rules(failures["clicks offscreen footer button"])
    assert (viewport[0].aspect, viewport[0].category) == (
        Aspect.AUTOMATION_FRAMEWORK,
        "Framework scrolling behavior",
    )

    disabled = apply_rules(failures["selects option while disabled"])
    assert (disabled[0].aspect, disabled[0].category) == (
        Aspect.TEST_SCRIPT_DESIGN,
        "Interaction readiness",
    )

    popup = apply_rules(failures["waits for new popup tab"])
    assert (popup[0].aspect, popup[0].category) == (
        Aspect.TEST_SCRIPT_DESIGN,
        "Cross-window/tab interaction",
    )


def test_design_and_complexity_fixture() -> None:
    failures = {f.test_title: f for f in parse_report(FIXTURES / "design_and_complexity.json")}

    fragile = apply_rules(failures["uses fragile nth-child selector"])
    assert (fragile[0].aspect, fragile[0].category) == (
        Aspect.TEST_SCRIPT_DESIGN,
        "Element locator design",
    )

    date_err = apply_rules(failures["checks outdated date string"])
    assert (date_err[0].aspect, date_err[0].category) == (
        Aspect.TEST_SCRIPT_DESIGN,
        "Test data specificity",
    )

    workflow = apply_rules(failures["skips new required terms step"])
    assert (workflow[0].aspect, workflow[0].category) == (
        Aspect.TEST_SCRIPT_DESIGN,
        "Alignment with application logic",
    )

    iframe = apply_rules(failures["fills field inside nested iframe"])
    assert (iframe[0].aspect, iframe[0].category) == (
        Aspect.WEB_APP_COMPLEXITY,
        "Complex iframe structure",
    )

    shadow = apply_rules(failures["targets element in shadow root"])
    assert (shadow[0].aspect, shadow[0].category) == (
        Aspect.WEB_APP_COMPLEXITY,
        "Deep shadow DOM structure",
    )


def test_not_stable_adds_secondary_framework_wait_label() -> None:
    failure = _make_failure(
        locator="locator('.animated-btn')",
        error_message=(
            "Call log:\n  - waiting for locator('.animated-btn')\n  - element is not stable"
        ),
    )
    pairs = {(label.aspect, label.category) for label in apply_rules(failure)}
    assert (Aspect.TEST_SCRIPT_DESIGN, "Interaction readiness") in pairs
    assert (Aspect.AUTOMATION_FRAMEWORK, "Framework wait behavior") in pairs


def test_incidental_gui_update_role_synonym_and_class_fuzzy_match() -> None:
    role_failure = _make_failure(
        locator="getByRole('button', { name: 'Create' })",
        error_message="Call log:\n  - waiting for getByRole('button', { name: 'Create' })",
        trace_data=TraceData(dom_roles=[("button", "Add")]),
    )
    role_labels = rule_incidental_gui_update(role_failure)
    assert len(role_labels) == 1
    assert role_labels[0].aspect == Aspect.WEB_APP_COMPLEXITY
    assert role_labels[0].category == "Incidental GUI update"

    cls_failure = _make_failure(
        locator="locator('.archive-item-btn')",
        error_message="Call log:\n  - waiting for locator('.archive-item-btn')",
        trace_data=TraceData(dom_classes=["archive-entry-btn", "header"]),
    )
    cls_labels = rule_incidental_gui_update(cls_failure)
    assert len(cls_labels) == 1
    assert "archive-entry-btn" in cls_labels[0].evidence

    syn_cls_failure = _make_failure(
        locator="locator('.delete-draft-btn')",
        error_message="Call log:\n  - waiting for locator('.delete-draft-btn')",
        trace_data=TraceData(dom_classes=["remove-draft-btn"]),
    )
    syn_labels = rule_incidental_gui_update(syn_cls_failure)
    assert len(syn_labels) == 1
    assert "remove-draft-btn" in syn_labels[0].evidence


def test_unknown_fixture_matches_no_rules() -> None:
    failure = parse_report(FIXTURES / "unknown_failure.json")[0]
    assert apply_rules(failure) == []


def test_http_4xx_trace_and_text_rules() -> None:
    trace_failure = _make_failure(
        error_message='Expected substring: "placed"\nReceived string: "failed"',
        trace_data=TraceData(
            network_4xx=[NetworkError(url="http://localhost/api/orders", status=422, method="POST")]
        ),
    )
    labels = apply_rules(trace_failure)
    assert labels[0].aspect == Aspect.APP_DEFECT
    assert labels[0].category == "HTTP 4xx error"
    assert labels[0].signals == 2
    assert "422" in labels[0].evidence

    text_failure = _make_failure(error_message="POST /api/coupon returned HTTP 409 Conflict")
    text_labels = apply_rules(text_failure)
    assert text_labels[0].aspect == Aspect.APP_DEFECT
    assert "409" in text_labels[0].evidence


def test_external_dns_failure_trace_text_and_verdict() -> None:
    from pw_blame.classify import Verdict, classify
    from pw_blame.parse import NetworkFailure

    trace_failure = _make_failure(
        error_message="Error: expect(locator).toBeVisible() failed",
        trace_data=TraceData(
            network_failures=[
                NetworkFailure(
                    url="https://docs.example.invalid/help",
                    failure_text="net::ERR_NAME_NOT_RESOLVED",
                    method="GET",
                )
            ]
        ),
    )
    labels = apply_rules(trace_failure)
    assert labels[0].aspect == Aspect.EXTERNAL_FACTORS
    assert labels[0].category == "External host unreachable (DNS)"
    assert labels[0].signals == 2
    assert classify(trace_failure, labels).verdict == Verdict.EXTERNAL

    text_failure = _make_failure(
        error_message="page.goto: net::ERR_NAME_NOT_RESOLVED at https://missing.invalid/"
    )
    text_labels = apply_rules(text_failure)
    assert text_labels[0].aspect == Aspect.EXTERNAL_FACTORS
    assert classify(text_failure, text_labels).verdict == Verdict.EXTERNAL

