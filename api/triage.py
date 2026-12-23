"""Vercel Python serverless function exposing pw-blame triage over HTTP."""

from __future__ import annotations

import base64
import json
import sys
import tempfile
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

# Ensure repo root is importable when invoked by Vercel's Python runtime.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from pw_blame import __version__  # noqa: E402
from pw_blame.classify import classify  # noqa: E402
from pw_blame.parse import (  # noqa: E402
    Failure,
    NetworkError,
    NetworkFailure,
    PageError,
    TraceData,
    extract_locator,
    parse_report,
    strip_ansi,
)
from pw_blame.report import render_json, render_markdown  # noqa: E402
from pw_blame.rules import RULES, apply_rules  # noqa: E402

_MAX_BODY_BYTES = 4 * 1024 * 1024  # 4 MB (under Vercel's 4.5 MB limit)


def _cors_headers() -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }


def _dict_to_trace_data(raw: dict[str, Any] | None) -> TraceData:
    if not isinstance(raw, dict):
        return TraceData()
    network_5xx = [
        NetworkError(
            url=str(item.get("url") or ""),
            status=int(item.get("status") or 500),
            method=str(item.get("method") or ""),
        )
        for item in raw.get("network_5xx", [])
        if isinstance(item, dict)
    ]
    network_4xx = [
        NetworkError(
            url=str(item.get("url") or ""),
            status=int(item.get("status") or 400),
            method=str(item.get("method") or ""),
        )
        for item in raw.get("network_4xx", [])
        if isinstance(item, dict)
    ]
    network_failures = [
        NetworkFailure(
            url=str(item.get("url") or ""),
            failure_text=str(item.get("failure_text") or ""),
            method=str(item.get("method") or ""),
        )
        for item in raw.get("network_failures", [])
        if isinstance(item, dict)
    ]
    page_errors = [
        PageError(
            message=str(item.get("message") or ""),
            name=str(item.get("name") or ""),
            stack=str(item.get("stack") or ""),
        )
        for item in raw.get("page_errors", [])
        if isinstance(item, dict)
    ]
    dom_roles = [
        (str(pair[0]), str(pair[1]))
        for pair in raw.get("dom_roles", [])
        if isinstance(pair, (list, tuple)) and len(pair) == 2
    ]
    return TraceData(
        network_5xx=network_5xx,
        network_4xx=network_4xx,
        network_failures=network_failures,
        page_errors=page_errors,
        dom_texts=[str(x) for x in raw.get("dom_texts", []) if isinstance(x, str)],
        dom_classes=[str(x) for x in raw.get("dom_classes", []) if isinstance(x, str)],
        dom_ids=[str(x) for x in raw.get("dom_ids", []) if isinstance(x, str)],
        dom_roles=dom_roles,
        iframe_texts=[str(x) for x in raw.get("iframe_texts", []) if isinstance(x, str)],
        iframe_ids=[str(x) for x in raw.get("iframe_ids", []) if isinstance(x, str)],
        iframe_classes=[str(x) for x in raw.get("iframe_classes", []) if isinstance(x, str)],
        has_iframe=bool(raw.get("has_iframe", False)),
        nested_iframe_depth=int(raw.get("nested_iframe_depth", 0) or 0),
    )


def _dict_to_failure(raw: dict[str, Any]) -> Failure:
    error_message = strip_ansi(str(raw.get("error_message") or ""))
    failed_step_raw = raw.get("failed_step")
    failed_step = (
        strip_ansi(str(failed_step_raw)) if failed_step_raw not in (None, "") else None
    )
    locator_raw = raw.get("locator")
    locator = (
        str(locator_raw).strip()
        if isinstance(locator_raw, str) and locator_raw.strip()
        else extract_locator(error_message, failed_step)
    )
    line_raw = raw.get("line")
    line = int(line_raw) if isinstance(line_raw, int) else None
    return Failure(
        test_title=str(raw.get("test_title") or "unnamed test"),
        file=str(raw.get("file") or "pasted.spec.ts"),
        line=line,
        error_message=error_message,
        error_stack=strip_ansi(str(raw.get("error_stack") or "")),
        error_snippet=strip_ansi(str(raw.get("error_snippet") or "")),
        failed_step=failed_step,
        locator=locator,
        status=str(raw.get("status") or ("flaky" if raw.get("flaky") else "unexpected")),
        retries=int(raw.get("retries", 0) or 0),
        flaky=bool(raw.get("flaky", False)),
        attachments={},
        stdout=strip_ansi(str(raw.get("stdout") or "")),
        stderr=strip_ansi(str(raw.get("stderr") or "")),
        trace_data=_dict_to_trace_data(raw.get("trace_data")),
        project_name=str(raw.get("project_name") or ""),
    )


def _inject_uploaded_attachments(
    report_data: dict[str, Any],
    trace_path: Path | None,
    error_context_path: Path | None,
) -> None:
    if trace_path is None and error_context_path is None:
        return

    def _walk(suites: list[dict[str, Any]]) -> None:
        for suite in suites:
            for spec in suite.get("specs", []):
                for test in spec.get("tests", []):
                    if test.get("status") not in {"unexpected", "flaky"}:
                        continue
                    for result in test.get("results", []):
                        if not isinstance(result, dict):
                            continue
                        atts = result.get("attachments")
                        if not isinstance(atts, list):
                            atts = []
                            result["attachments"] = atts
                        existing = {
                            str(a.get("name")) for a in atts if isinstance(a, dict)
                        }
                        if trace_path is not None and "trace" not in existing:
                            atts.append({"name": "trace", "path": str(trace_path)})
                        if error_context_path is not None and "error-context" not in existing:
                            atts.append(
                                {"name": "error-context", "path": str(error_context_path)}
                            )
            _walk(suite.get("suites", []))

    suites = report_data.get("suites")
    if isinstance(suites, list):
        _walk(suites)


def _diagnose_failures(failures: list[Failure]) -> dict[str, Any]:
    diagnoses = [classify(f, apply_rules(f)) for f in failures]
    result: dict[str, Any] = json.loads(render_json(diagnoses))
    result["markdown"] = render_markdown(diagnoses)
    return result


def _handle_report_mode(payload: dict[str, Any]) -> dict[str, Any]:
    raw_report = payload.get("report")
    if isinstance(raw_report, str):
        try:
            report_data = json.loads(raw_report)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid report JSON: {exc}") from exc
    elif isinstance(raw_report, dict):
        report_data = json.loads(json.dumps(raw_report))
    else:
        raise ValueError("Missing 'report' (JSON object or string) for mode='report'.")

    if not isinstance(report_data, dict) or not isinstance(report_data.get("suites"), list):
        raise ValueError("Report JSON must be an object containing a 'suites' array.")

    with tempfile.TemporaryDirectory(prefix="pw-blame-") as tmp:
        tmp_dir = Path(tmp)
        trace_path: Path | None = None
        ec_path: Path | None = None

        trace_b64 = payload.get("trace_zip_b64")
        if isinstance(trace_b64, str) and trace_b64.strip():
            encoded = trace_b64.strip()
            if "," in encoded and encoded.startswith("data:"):
                encoded = encoded.split(",", 1)[1]
            try:
                trace_bytes = base64.b64decode(encoded, validate=True)
            except ValueError as exc:
                raise ValueError(f"Invalid base64 in 'trace_zip_b64': {exc}") from exc
            trace_path = tmp_dir / "trace.zip"
            trace_path.write_bytes(trace_bytes)

        ec_text = payload.get("error_context")
        if isinstance(ec_text, str) and ec_text.strip():
            ec_path = tmp_dir / "error-context.md"
            ec_path.write_text(ec_text, encoding="utf-8")

        _inject_uploaded_attachments(report_data, trace_path, ec_path)
        report_file = tmp_dir / "report.json"
        report_file.write_text(json.dumps(report_data), encoding="utf-8")
        failures = parse_report(report_file, trace_dir=tmp_dir)
        return _diagnose_failures(failures)


def _handle_failures_mode(payload: dict[str, Any]) -> dict[str, Any]:
    raw_failures = payload.get("failures")
    if not isinstance(raw_failures, list):
        raise ValueError("Missing 'failures' array for mode='failures'.")
    failures = [_dict_to_failure(item) for item in raw_failures if isinstance(item, dict)]
    return _diagnose_failures(failures)


def _handle_snippet_mode(payload: dict[str, Any]) -> dict[str, Any]:
    error_message = str(payload.get("error_message") or "").strip()
    if not error_message:
        raise ValueError("Missing 'error_message' for mode='snippet'.")

    trace_raw: dict[str, Any] = {}
    http_status_raw = payload.get("http_status")
    http_url = str(payload.get("http_url") or "/api/request").strip() or "/api/request"
    if http_status_raw not in (None, ""):
        try:
            http_status = int(http_status_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("'http_status' must be an integer.") from exc
        if http_status >= 500:
            trace_raw["network_5xx"] = [{"url": http_url, "status": http_status, "method": "POST"}]
        elif 400 <= http_status < 500:
            trace_raw["network_4xx"] = [{"url": http_url, "status": http_status, "method": "POST"}]

    page_error = str(payload.get("page_error") or "").strip()
    if page_error:
        name = page_error.split(":", 1)[0].strip() if ":" in page_error else ""
        trace_raw["page_errors"] = [{"message": page_error, "name": name}]

    dns_error = str(payload.get("dns_error") or "").strip()
    if dns_error:
        trace_raw["network_failures"] = [
            {
                "url": http_url if http_url != "/api/request" else "https://external.invalid/",
                "failure_text": dns_error,
                "method": "GET",
            }
        ]

    if isinstance(payload.get("dom_roles"), list):
        trace_raw["dom_roles"] = payload["dom_roles"]
    if isinstance(payload.get("dom_classes"), list):
        trace_raw["dom_classes"] = payload["dom_classes"]

    failure = _dict_to_failure(
        {
            "test_title": str(payload.get("test_title") or "pasted failure").strip()
            or "pasted failure",
            "file": "snippet.spec.ts",
            "error_message": error_message,
            "failed_step": payload.get("failed_step"),
            "locator": payload.get("locator"),
            "flaky": bool(payload.get("flaky", False)),
            "trace_data": trace_raw,
        }
    )
    return _diagnose_failures([failure])


def triage_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a JSON triage request across report, failures, and snippet modes."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    mode = str(payload.get("mode") or "report").strip().lower()
    if mode == "report":
        return _handle_report_mode(payload)
    if mode == "failures":
        return _handle_failures_mode(payload)
    if mode == "snippet":
        return _handle_snippet_mode(payload)
    raise ValueError(f"Unsupported mode '{mode}'. Use 'report', 'failures', or 'snippet'.")


class handler(BaseHTTPRequestHandler):  # noqa: N801
    """Vercel Python serverless handler for GET/POST/OPTIONS /api/triage."""

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in _cors_headers().items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        for key, value in _cors_headers().items():
            self.send_header(key, value)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._send_json(
            200,
            {
                "ok": True,
                "service": "pw-blame",
                "version": __version__,
                "rules_count": len(RULES),
            },
        )

    def do_POST(self) -> None:  # noqa: N802
        length_header = self.headers.get("Content-Length", "0")
        try:
            length = int(length_header)
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return

        if length < 0 or length > _MAX_BODY_BYTES:
            self._send_json(413, {"error": "Request body exceeds 4 MB limit."})
            return

        raw_body = self.rfile.read(length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": f"Invalid JSON body: {exc}"})
            return

        try:
            response = triage_payload(payload)
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        self._send_json(200, response)
