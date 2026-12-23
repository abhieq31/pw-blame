"""Parse Playwright JSON reporter output into structured Failure objects."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")

_PASSING_STATUSES = {"passed", "skipped"}

_LOCATOR_PATTERNS = (
    re.compile(r"strict mode violation:\s*(.+?)\s+resolved to \d+ elements", re.IGNORECASE),
    re.compile(
        r"waiting for\s+((?:locator|getBy[A-Za-z]+|frameLocator)\([^\n]*?\))"
        r"(?:\s+to\s+[^\n]+|\s*$)",
        re.IGNORECASE,
    ),
    re.compile(r"waiting for\s+((?:locator|getBy[A-Za-z]+|frameLocator)[^\n]+)", re.IGNORECASE),
    re.compile(r"^Locator:\s*(.+)$", re.MULTILINE),
)


@dataclass(slots=True)
class NetworkError:
    """HTTP 5xx network response extracted from a Playwright trace."""

    url: str
    status: int
    method: str = ""


@dataclass(slots=True)
class PageError:
    """Uncaught browser pageerror event extracted from a Playwright trace."""

    message: str
    name: str = ""
    stack: str = ""


@dataclass(slots=True)
class TraceData:
    """Optional diagnostic context parsed from trace.zip and error-context attachments."""

    network_5xx: list[NetworkError] = field(default_factory=list)
    page_errors: list[PageError] = field(default_factory=list)
    dom_texts: list[str] = field(default_factory=list)
    dom_classes: list[str] = field(default_factory=list)
    dom_ids: list[str] = field(default_factory=list)
    dom_roles: list[tuple[str, str]] = field(default_factory=list)
    iframe_texts: list[str] = field(default_factory=list)
    iframe_ids: list[str] = field(default_factory=list)
    iframe_classes: list[str] = field(default_factory=list)
    has_iframe: bool = False
    nested_iframe_depth: int = 0


@dataclass(slots=True)
class Failure:
    """Normalized representation of a failed or flaky Playwright test."""

    test_title: str
    file: str
    line: int | None
    error_message: str
    error_stack: str
    error_snippet: str
    failed_step: str | None
    locator: str | None
    status: str
    retries: int
    flaky: bool
    attachments: dict[str, str]
    stdout: str
    stderr: str
    trace_data: TraceData = field(default_factory=TraceData)
    project_name: str = ""


def strip_ansi(text: str) -> str:
    """Remove ANSI color/control escape sequences from Playwright output."""
    return ANSI_RE.sub("", text)


def _flatten_output_chunks(chunks: Any) -> str:
    if not isinstance(chunks, list):
        return ""
    parts: list[str] = []
    for chunk in chunks:
        if isinstance(chunk, dict):
            text = chunk.get("text")
            if isinstance(text, str):
                parts.append(text)
        elif isinstance(chunk, str):
            parts.append(chunk)
    return strip_ansi("".join(parts))


def _find_deepest_failed_step(steps: list[dict[str, Any]]) -> str | None:
    """Walk nested Playwright step trees and return the deepest step with an error."""
    found: str | None = None
    for step in steps:
        nested = _find_deepest_failed_step(step.get("steps", []))
        if nested:
            found = nested
        elif step.get("error"):
            title = step.get("title")
            if isinstance(title, str) and title.strip():
                found = strip_ansi(title.strip())
    return found


def extract_locator(error_message: str, failed_step: str | None = None) -> str | None:
    """Extract the target locator expression from a Playwright error or failed step."""
    sources = [error_message]
    if failed_step:
        sources.append(failed_step)
    for text in sources:
        if not text:
            continue
        for pattern in _LOCATOR_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(1).strip()
        frame_match = re.search(r"(frameLocator\(.+?\))", text)
        if frame_match:
            return frame_match.group(1).strip()
    return None


def _select_error_result(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the last non-passing result entry, falling back to the last entry."""
    for result in reversed(results):
        if result.get("status") not in _PASSING_STATUSES:
            return result
    return results[-1] if results else None


def _is_flaky_test(test: dict[str, Any], results: list[dict[str, Any]]) -> bool:
    if test.get("status") == "flaky":
        return True
    saw_failure = False
    for result in results:
        status = result.get("status")
        if status not in _PASSING_STATUSES:
            saw_failure = True
        elif saw_failure and status == "passed":
            return True
    return False


def _extract_error_fields(result: dict[str, Any]) -> tuple[str, str, str]:
    error = result.get("error") if isinstance(result.get("error"), dict) else None
    errors = result.get("errors")
    candidates = (
        [item for item in errors if isinstance(item, dict)] if isinstance(errors, list) else []
    )

    if error is None and candidates:
        error = candidates[0]
    elif error is not None and candidates:
        base_msg = strip_ansi(str(error.get("message") or "")).strip()
        if base_msg.startswith("Test timeout of ") and "Call log:" not in base_msg:
            for cand in candidates:
                cand_msg = strip_ansi(str(cand.get("message") or ""))
                if "Call log:" in cand_msg or "waiting for " in cand_msg:
                    error = cand
                    break

    if error is None:
        error = {}
    message = strip_ansi(str(error.get("message") or ""))
    stack = strip_ansi(str(error.get("stack") or ""))
    snippet = strip_ansi(str(error.get("snippet") or ""))
    return message, stack, snippet


def _extract_attachments(result: dict[str, Any]) -> tuple[dict[str, str], list[dict[str, Any]]]:
    raw_attachments = result.get("attachments")
    if not isinstance(raw_attachments, list):
        return {}, []
    mapping: dict[str, str] = {}
    for item in raw_attachments:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        path = item.get("path")
        if isinstance(name, str) and isinstance(path, str) and path:
            mapping[name] = path
    return mapping, [item for item in raw_attachments if isinstance(item, dict)]


def load_trace_data(
    attachments: dict[str, str],
    report_path: Path,
    trace_dir: Path | None = None,
    raw_attachments: list[dict[str, Any]] | None = None,
) -> TraceData:
    """Load optional trace/snapshot diagnostics for a failure.

    Returns empty TraceData when trace parsing is unavailable or artifacts are missing.
    """
    _ = (attachments, report_path, trace_dir, raw_attachments)
    return TraceData()


def _build_title(suite_titles: list[str], spec_title: str) -> str:
    parts = [title.strip() for title in suite_titles if title and title.strip()]
    if spec_title and spec_title.strip():
        parts.append(spec_title.strip())
    return " > ".join(parts)


def parse_report(report_path: str | Path, trace_dir: str | Path | None = None) -> list[Failure]:
    """Parse a Playwright JSON report into a list of Failure objects."""
    path = Path(report_path)
    resolved_trace_dir = Path(trace_dir) if trace_dir is not None else None
    data = json.loads(path.read_text(encoding="utf-8"))
    failures: list[Failure] = []

    def _walk_suites(suites: list[dict[str, Any]], parent_titles: list[str]) -> None:
        for suite in suites:
            suite_title = str(suite.get("title") or "")
            suite_file = str(suite.get("file") or "")
            next_titles = list(parent_titles)
            # Playwright sets top-level suite titles to the spec filename; omit that noise.
            if suite_title and suite_title != suite_file and not (
                not parent_titles and suite_title.endswith((".spec.ts", ".spec.js", ".test.ts"))
            ):
                next_titles.append(suite_title)

            for spec in suite.get("specs", []):
                spec_title = str(spec.get("title") or "")
                spec_file = str(spec.get("file") or suite_file)
                spec_line = spec.get("line")
                for test in spec.get("tests", []):
                    results = test.get("results", [])
                    if not isinstance(results, list):
                        results = []
                    status = str(test.get("status") or "")
                    flaky = _is_flaky_test(test, results)
                    if status not in {"unexpected", "flaky"} and not flaky:
                        continue

                    result = _select_error_result(results)
                    if result is None:
                        continue

                    error_message, error_stack, error_snippet = _extract_error_fields(result)
                    failed_step = _find_deepest_failed_step(result.get("steps", []))
                    locator = extract_locator(error_message, failed_step)
                    attachments, raw_attachments = _extract_attachments(result)
                    retry_values = [
                        int(item.get("retry", 0))
                        for item in results
                        if isinstance(item, dict) and item.get("retry") is not None
                    ]
                    retries = max(max(retry_values, default=0), max(len(results) - 1, 0))
                    trace_data = load_trace_data(
                        attachments=attachments,
                        report_path=path,
                        trace_dir=resolved_trace_dir,
                        raw_attachments=raw_attachments,
                    )

                    failures.append(
                        Failure(
                            test_title=_build_title(next_titles, spec_title),
                            file=spec_file,
                            line=int(spec_line) if isinstance(spec_line, int) else None,
                            error_message=error_message,
                            error_stack=error_stack,
                            error_snippet=error_snippet,
                            failed_step=failed_step,
                            locator=locator,
                            status=status or str(result.get("status") or "failed"),
                            retries=retries,
                            flaky=flaky,
                            attachments=attachments,
                            stdout=_flatten_output_chunks(result.get("stdout")),
                            stderr=_flatten_output_chunks(result.get("stderr")),
                            trace_data=trace_data,
                            project_name=str(test.get("projectName") or ""),
                        )
                    )

            _walk_suites(suite.get("suites", []), next_titles)

    _walk_suites(data.get("suites", []), [])
    return failures
