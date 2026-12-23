"""Command-line entry point for pw-blame."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _has_failures(report_data: dict) -> bool:
    """Return True if a Playwright JSON report contains any unexpected or flaky test."""

    def _walk(suites: list[dict]) -> bool:
        for suite in suites:
            for spec in suite.get("specs", []):
                for test in spec.get("tests", []):
                    if test.get("status") in {"unexpected", "flaky"}:
                        return True
            if _walk(suite.get("suites", [])):
                return True
        return False

    return _walk(report_data.get("suites", []))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pw-blame",
        description="Triage failing Playwright tests: fix the test, or file a bug?",
    )
    parser.add_argument("report", type=Path, help="Path to Playwright JSON report")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    report_data = json.loads(args.report.read_text(encoding="utf-8"))
    if not _has_failures(report_data):
        print("No failures found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
