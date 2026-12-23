"""Unit tests for pw_blame.parse."""

from __future__ import annotations

from pathlib import Path

from pw_blame.parse import extract_locator, parse_report, strip_ansi

FIXTURES = Path(__file__).parent / "fixtures"


def test_strip_ansi() -> None:
    raw = "\x1b[31mError:\x1b[39m \x1b[2mlocator.click\x1b[22m"
    assert strip_ansi(raw) == "Error: locator.click"


def test_empty_report_returns_no_failures() -> None:
    assert parse_report(FIXTURES / "empty_report.json") == []


def test_passing_report_returns_no_failures() -> None:
    assert parse_report(FIXTURES / "passing_report.json") == []


def test_strict_mode_violation_fields_and_ansi_stripping() -> None:
    failures = parse_report(FIXTURES / "strict_mode_violation.json")
    assert len(failures) == 1
    failure = failures[0]

    assert failure.test_title == "Header navigation > opens checkout from header"
    assert failure.file == "header.spec.ts"
    assert failure.line == 14
    assert failure.project_name == "chromium"
    assert failure.flaky is False
    assert failure.retries == 0
    assert "\x1b[" not in failure.error_message
    assert "\x1b[" not in failure.error_stack
    assert "\x1b[" not in failure.error_snippet
    assert failure.failed_step == "Click getByRole('button', { name: 'Checkout' })"
    assert failure.locator == "getByRole('button', { name: 'Checkout' })"
    assert failure.attachments["trace"] == "test-results/header-opens-checkout/trace.zip"
    assert "screenshot" in failure.attachments
    assert failure.stdout == "opening page\n"
    assert failure.stderr == "warning line\n"


def test_flaky_retry_detection_keeps_failure_details() -> None:
    failures = parse_report(FIXTURES / "flaky_retry.json")
    assert len(failures) == 1
    failure = failures[0]

    assert failure.flaky is True
    assert failure.retries == 1
    assert failure.status == "flaky"
    assert failure.locator == "locator('.metric-refresh')"
    assert failure.failed_step == "Click locator('.metric-refresh')"


def test_extract_locator_variants() -> None:
    msg = "Call log:\n  - waiting for getByRole('button', { name: 'Save' })"
    assert extract_locator(msg) == "getByRole('button', { name: 'Save' })"
    assert (
        extract_locator("expect(locator).toHaveText()\nLocator: locator('#due-banner')")
        == "locator('#due-banner')"
    )
    frame_msg = "waiting for frameLocator('#outer').locator('#card')"
    assert extract_locator(frame_msg) == "frameLocator('#outer').locator('#card')"
