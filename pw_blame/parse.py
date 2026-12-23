"""Parse Playwright JSON reporter output into structured Failure objects."""

from __future__ import annotations

import base64
import json
import re
import zipfile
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
    """HTTP 4xx/5xx network response extracted from a Playwright trace."""

    url: str
    status: int
    method: str = ""


@dataclass(slots=True)
class NetworkFailure:
    """Failed network request (e.g. DNS resolution error) extracted from a trace."""

    url: str
    failure_text: str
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
    network_4xx: list[NetworkError] = field(default_factory=list)
    network_failures: list[NetworkFailure] = field(default_factory=list)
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


_SNAPSHOT_BLOCK_RE = re.compile(
    r"^#\s*Page snapshot\s*\n+```(?:yaml)?\n(.*?)\n```",
    re.MULTILINE | re.DOTALL,
)
_ARIA_LINE_RE = re.compile(r'^\s*-\s+([a-zA-Z0-9_-]+)\s+"([^"]+)"', re.MULTILINE)
_TAG_TO_ROLE = {
    "BUTTON": "button",
    "A": "link",
    "H1": "heading",
    "H2": "heading",
    "H3": "heading",
    "H4": "heading",
    "H5": "heading",
    "H6": "heading",
    "INPUT": "textbox",
    "SELECT": "combobox",
}


def _dedupe(items: list[Any]) -> list[Any]:
    return list(dict.fromkeys(items))


def _resolve_attachment(
    path_str: str,
    report_path: Path,
    trace_dir: Path | None = None,
) -> Path | None:
    raw = Path(path_str)
    candidates: list[Path] = [raw]
    if not raw.is_absolute():
        candidates.append(report_path.parent / raw)
    if trace_dir is not None:
        candidates.append(trace_dir / raw)
        candidates.append(trace_dir / raw.name)
        if raw.parent.name:
            candidates.append(trace_dir / raw.parent.name / raw.name)
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def _extract_inline_text(
    raw_attachments: list[dict[str, Any]] | None,
    name: str,
) -> str | None:
    if not raw_attachments:
        return None
    for item in raw_attachments:
        if item.get("name") == name and isinstance(item.get("body"), str):
            try:
                return base64.b64decode(item["body"]).decode("utf-8", errors="ignore")
            except (ValueError, UnicodeDecodeError):
                return None
    return None


def _parse_error_context(text: str, trace: TraceData) -> None:
    block_match = _SNAPSHOT_BLOCK_RE.search(text)
    if not block_match:
        return
    yaml_block = block_match.group(1)
    for role, name in _ARIA_LINE_RE.findall(yaml_block):
        trace.dom_roles.append((role.lower(), name.strip()))
        if name.strip():
            trace.dom_texts.append(name.strip())


def _extract_node_text(node: list[Any]) -> str:
    parts: list[str] = []
    for child in node[2:]:
        if isinstance(child, str):
            cleaned = child.strip()
            if cleaned:
                parts.append(cleaned)
        elif (
            isinstance(child, list)
            and len(child) >= 2
            and isinstance(child[0], str)
            and isinstance(child[1], dict)
        ):
            nested = _extract_node_text(child)
            if nested:
                parts.append(nested)
    return " ".join(parts).strip()


def _walk_snapshot_node(
    node: Any,
    *,
    is_main_frame: bool,
    trace: TraceData,
) -> None:
    # Playwright compresses repeated nodes as [snapshotIdx, nodeIdx] integer tuples; skip them.
    if not (
        isinstance(node, list)
        and len(node) >= 2
        and isinstance(node[0], str)
        and isinstance(node[1], dict)
    ):
        return

    tag = node[0].upper()
    attrs = node[1]
    classes = attrs.get("class")
    if isinstance(classes, str):
        tokens = [cls.strip() for cls in classes.split() if cls.strip()]
        if is_main_frame:
            trace.dom_classes.extend(tokens)
        else:
            trace.iframe_classes.extend(tokens)

    elem_id = attrs.get("id")
    if isinstance(elem_id, str) and elem_id.strip():
        if is_main_frame:
            trace.dom_ids.append(elem_id.strip())
        else:
            trace.iframe_ids.append(elem_id.strip())

    role = attrs.get("role")
    aria_label = attrs.get("aria-label")
    text = ""
    if tag in {"BUTTON", "A", "H1", "H2", "H3", "H4", "H5", "H6", "LABEL"}:
        text = _extract_node_text(node)
        if text:
            if is_main_frame:
                trace.dom_texts.append(text)
            else:
                trace.iframe_texts.append(text)

    if is_main_frame:
        resolved_role = (
            role.strip().lower()
            if isinstance(role, str) and role.strip()
            else _TAG_TO_ROLE.get(tag, "")
        )
        accessible_name = (
            aria_label.strip() if isinstance(aria_label, str) and aria_label.strip() else text
        )
        if resolved_role and accessible_name:
            trace.dom_roles.append((resolved_role, accessible_name))

    for child in node[2:]:
        if isinstance(child, list):
            _walk_snapshot_node(child, is_main_frame=is_main_frame, trace=trace)


_BENIGN_404_SUFFIXES = ("/favicon.ico", "/robots.txt", ".map")
_BENIGN_404_SUBSTRINGS = ("apple-touch-icon",)


def _is_benign_404(url: str) -> bool:
    path = url.split("?", 1)[0].split("#", 1)[0].lower()
    return path.endswith(_BENIGN_404_SUFFIXES) or any(
        token in path for token in _BENIGN_404_SUBSTRINGS
    )


def _parse_network_jsonl(content: str, trace: TraceData) -> None:
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") != "resource-snapshot":
            continue
        snap = obj.get("snapshot")
        if not isinstance(snap, dict):
            continue
        response = snap.get("response")
        request = snap.get("request")
        if not isinstance(response, dict):
            continue
        url = str(request.get("url") or "") if isinstance(request, dict) else ""
        method = str(request.get("method") or "") if isinstance(request, dict) else ""
        failure_text = response.get("_failureText")
        if isinstance(failure_text, str) and failure_text.strip():
            trace.network_failures.append(
                NetworkFailure(url=url, failure_text=failure_text.strip(), method=method)
            )
        status = response.get("status")
        if isinstance(status, int) and status >= 500:
            trace.network_5xx.append(NetworkError(url=url, status=status, method=method))
        elif isinstance(status, int) and 400 <= status < 500:
            if status == 404 and _is_benign_404(url):
                continue
            trace.network_4xx.append(NetworkError(url=url, status=status, method=method))


def _parse_trace_jsonl(
    content: str,
    trace: TraceData,
    child_frame_ids: set[str],
) -> None:
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue

        event_type = obj.get("type")
        # Browser pageError events only; ignore test.trace's type=="error" (Playwright assertions).
        if event_type == "event" and obj.get("method") == "pageError":
            params = obj.get("params") if isinstance(obj.get("params"), dict) else {}
            outer = params.get("error") if isinstance(params.get("error"), dict) else {}
            inner = outer.get("error") if isinstance(outer.get("error"), dict) else outer
            message = strip_ansi(str(inner.get("message") or "")).strip()
            name = str(inner.get("name") or "").strip()
            stack = strip_ansi(str(inner.get("stack") or "")).strip()
            if message or name:
                trace.page_errors.append(PageError(message=message, name=name, stack=stack))
            continue

        if event_type == "frame-snapshot":
            snap = obj.get("snapshot")
            if not isinstance(snap, dict):
                continue
            is_main = bool(snap.get("isMainFrame", True))
            if not is_main:
                trace.has_iframe = True
                frame_id = snap.get("frameId")
                if isinstance(frame_id, str) and frame_id:
                    child_frame_ids.add(frame_id)
            _walk_snapshot_node(snap.get("html"), is_main_frame=is_main, trace=trace)


def load_trace_data(
    attachments: dict[str, str],
    report_path: Path,
    trace_dir: Path | None = None,
    raw_attachments: list[dict[str, Any]] | None = None,
) -> TraceData:
    """Load optional trace.zip and error-context.md diagnostics for a failure.

    Best-effort: skips missing or corrupt files gracefully without raising.
    """
    trace = TraceData()

    # 1) error-context.md (file path or inline base64 body).
    ec_text: str | None = None
    ec_path_str = attachments.get("error-context")
    if ec_path_str:
        ec_path = _resolve_attachment(ec_path_str, report_path, trace_dir)
        if ec_path is not None:
            try:
                ec_text = ec_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                ec_text = None
    if ec_text is None:
        ec_text = _extract_inline_text(raw_attachments, "error-context")
    if ec_text:
        _parse_error_context(ec_text, trace)

    # 2) trace.zip (.network for 5xx responses, .trace for pageError + frame snapshots).
    trace_path_str = attachments.get("trace")
    if trace_path_str:
        zip_path = _resolve_attachment(trace_path_str, report_path, trace_dir)
        if zip_path is not None:
            child_frame_ids: set[str] = set()
            try:
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for entry in zf.namelist():
                        try:
                            if entry.endswith(".network"):
                                content = zf.read(entry).decode("utf-8", errors="ignore")
                                _parse_network_jsonl(content, trace)
                            elif entry.endswith(".trace"):
                                content = zf.read(entry).decode("utf-8", errors="ignore")
                                _parse_trace_jsonl(content, trace, child_frame_ids)
                        except (OSError, KeyError, zipfile.BadZipFile):
                            continue
            except (OSError, zipfile.BadZipFile):
                pass
            trace.nested_iframe_depth = len(child_frame_ids)

    trace.dom_texts = _dedupe(trace.dom_texts)
    trace.dom_classes = _dedupe(trace.dom_classes)
    trace.dom_ids = _dedupe(trace.dom_ids)
    trace.dom_roles = _dedupe(trace.dom_roles)
    trace.iframe_texts = _dedupe(trace.iframe_texts)
    trace.iframe_ids = _dedupe(trace.iframe_ids)
    trace.iframe_classes = _dedupe(trace.iframe_classes)
    return trace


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
