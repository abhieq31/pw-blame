"""Command-line entry point for pw-blame."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from rich.console import Console

from pw_blame.classify import Diagnosis, classify
from pw_blame.llm import explain_diagnosis
from pw_blame.parse import parse_report
from pw_blame.report import render_json, render_markdown, render_terminal_table
from pw_blame.rules import apply_rules


def _explain_if_enabled(diagnoses: list[Diagnosis], enabled: bool) -> None:
    """Attach optional Gemini explanations without modifying rule verdicts."""
    if not enabled or not diagnoses:
        return
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        print(
            "pw-blame: --explain skipped (GEMINI_API_KEY is not set).",
            file=sys.stderr,
        )
        return
    for diag in diagnoses:
        diag.llm_explanation = explain_diagnosis(diag)


def triage_report(
    report_path: Path,
    trace_dir: Path | None = None,
    explain: bool = False,
) -> list[Diagnosis]:
    """Parse, apply rules, classify, and optionally attach LLM explanations."""
    failures = parse_report(report_path, trace_dir=trace_dir)
    diagnoses = [classify(failure, apply_rules(failure)) for failure in failures]
    _explain_if_enabled(diagnoses, explain)
    return diagnoses


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pw-blame",
        description="Triage failing Playwright tests: fix the test, or file a bug?",
    )
    parser.add_argument("report", type=Path, help="Path to Playwright JSON report")
    parser.add_argument(
        "--trace-dir",
        type=Path,
        default=None,
        help="Optional directory containing Playwright trace.zip and error-context artifacts",
    )
    parser.add_argument(
        "--md",
        type=Path,
        default=None,
        help="Write a PR-comment-ready Markdown summary to this path",
    )
    parser.add_argument(
        "--json",
        dest="json_out",
        type=Path,
        default=None,
        help="Write structured JSON triage output to this path",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Optionally add Gemini explanations (requires GEMINI_API_KEY and google-genai)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    diagnoses = triage_report(
        report_path=args.report,
        trace_dir=args.trace_dir,
        explain=args.explain,
    )

    render_terminal_table(diagnoses, console=Console())

    if args.md is not None:
        args.md.parent.mkdir(parents=True, exist_ok=True)
        args.md.write_text(render_markdown(diagnoses), encoding="utf-8")

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(render_json(diagnoses), encoding="utf-8")

    # Triage tool, not a CI gate: always exit 0 for valid reports.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
