"""Unit tests for pw_blame.report."""

from __future__ import annotations

import json
from pathlib import Path

from pw_blame.classify import classify
from pw_blame.parse import parse_report
from pw_blame.report import render_json, render_markdown, render_terminal_table
from pw_blame.rules import apply_rules

FIXTURES = Path(__file__).parent / "fixtures"


def _diagnose(fixture_name: str):
    return [classify(f, apply_rules(f)) for f in parse_report(FIXTURES / fixture_name)]


def test_render_empty_outputs() -> None:
    assert "No failures found." in render_terminal_table([])
    assert "No failures found." in render_markdown([])
    parsed = json.loads(render_json([]))
    assert parsed["summary"]["total"] == 0
    assert parsed["results"] == []


def test_render_terminal_markdown_and_json_for_strict_mode() -> None:
    diagnoses = _diagnose("strict_mode_violation.json")
    diagnoses[0].llm_explanation = "Scope the locator to the header landmark."

    from io import StringIO

    from rich.console import Console

    buf = StringIO()
    render_terminal_table(diagnoses, console=Console(file=buf, width=260, force_terminal=False))
    term = buf.getvalue()
    assert "TEST_BROKEN" in term
    category_col = " ".join(
        line.split("│")[3].strip() for line in term.splitlines() if line.startswith("│")
    )
    assert "DOM element redundancy (Web app complexity)" in category_col
    assert "LLM suggestion" in term

    md = render_markdown(diagnoses)
    assert "## pw-blame Triage Report" in md
    assert "| Test | Verdict | Category (Aspect) | Confidence | Evidence | Fix |" in md
    assert "<details>" in md
    assert "### LLM suggestion" in md

    payload = json.loads(render_json(diagnoses))
    assert payload["summary"]["total"] == 1
    assert payload["summary"]["by_verdict"] == {"TEST_BROKEN": 1}
    assert payload["results"][0]["primary_category"] == "DOM element redundancy"
    assert len(payload["results"][0]["labels"]) == 2
    assert payload["results"][0]["llm_explanation"] == "Scope the locator to the header landmark."


def test_markdown_escapes_pipes_and_marks_flaky() -> None:
    diagnoses = _diagnose("flaky_retry.json")
    diagnoses[0].evidence = "a | b\nsecond line"
    md = render_markdown(diagnoses)
    assert "`[FLAKY]`" in md
    assert "a \\| b second line" in md
    assert "`FLAKY`" not in md.split("All matched labels")[1]
