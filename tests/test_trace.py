"""Unit tests for Playwright trace.zip and error-context parsing."""

from __future__ import annotations

import base64
import json
import zipfile
from pathlib import Path

from pw_blame.parse import load_trace_data, parse_report


def _build_trace_zip(zip_path: Path) -> None:
    network_lines = [
        json.dumps(
            {
                "type": "resource-snapshot",
                "snapshot": {
                    "request": {"method": "GET", "url": "http://127.0.0.1/ok"},
                    "response": {"status": 200},
                },
            }
        ),
        json.dumps(
            {
                "type": "resource-snapshot",
                "snapshot": {
                    "request": {"method": "POST", "url": "http://127.0.0.1/api/pay"},
                    "response": {"status": 502},
                },
            }
        ),
    ]
    test_trace_lines = [
        # Playwright assertion error in test.trace must NOT be treated as a browser pageerror.
        json.dumps({"type": "error", "message": "expect(locator).toHaveText failed"}),
    ]
    app_trace_lines = [
        json.dumps(
            {
                "type": "event",
                "class": "BrowserContext",
                "method": "pageError",
                "params": {
                    "error": {
                        "error": {
                            "name": "TypeError",
                            "message": "Cannot read properties of null",
                            "stack": "TypeError: Cannot read properties of null\n    at app.js:9:3",
                        }
                    }
                },
            }
        ),
        json.dumps(
            {
                "type": "frame-snapshot",
                "snapshot": {
                    "frameId": "main",
                    "isMainFrame": True,
                    "html": [
                        "HTML",
                        {},
                        [
                            "BODY",
                            {},
                            ["BUTTON", {"class": "primary-btn save-action", "id": "save"}, "Save"],
                            [[1, 12]],  # compressed back-reference tuple; must be skipped
                        ],
                    ],
                },
            }
        ),
        json.dumps(
            {
                "type": "frame-snapshot",
                "snapshot": {
                    "frameId": "frame-outer",
                    "isMainFrame": False,
                    "html": ["HTML", {}, ["BODY", {}, ["DIV", {"id": "outer-box"}, "Outer"]]],
                },
            }
        ),
        json.dumps(
            {
                "type": "frame-snapshot",
                "snapshot": {
                    "frameId": "frame-inner",
                    "isMainFrame": False,
                    "html": [
                        "HTML",
                        {},
                        ["BODY", {}, ["INPUT", {"id": "secret-field", "class": "card-input"}]],
                    ],
                },
            }
        ),
        json.dumps(
            {
                "type": "frame-snapshot",
                "snapshot": {
                    "frameId": "frame-inner",
                    "isMainFrame": False,
                    "html": [[2, 7]],
                },
            }
        ),
    ]
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("1-trace.network", "\n".join(network_lines))
        zf.writestr("test.trace", "\n".join(test_trace_lines))
        zf.writestr("1-trace.trace", "\n".join(app_trace_lines))


def test_load_trace_data_extracts_5xx_pageerror_dom_and_iframes(tmp_path: Path) -> None:
    trace_zip = tmp_path / "trace.zip"
    _build_trace_zip(trace_zip)

    error_ctx = tmp_path / "error-context.md"
    error_ctx.write_text(
        """# Error details

```
- button "ShouldNotBeParsed"
```

# Page snapshot

```yaml
- main [ref=e1]:
  - button "Confirm Order" [ref=e2]
  - link "Help" [ref=e3]
```

# Test source

```ts
- button "AlsoIgnored"
```
""",
        encoding="utf-8",
    )

    trace_data = load_trace_data(
        attachments={"trace": str(trace_zip), "error-context": str(error_ctx)},
        report_path=tmp_path / "report.json",
    )

    assert len(trace_data.network_5xx) == 1
    assert trace_data.network_5xx[0].status == 502
    assert trace_data.network_5xx[0].method == "POST"
    assert trace_data.network_5xx[0].url == "http://127.0.0.1/api/pay"

    assert len(trace_data.page_errors) == 1
    assert trace_data.page_errors[0].name == "TypeError"
    assert "Cannot read properties of null" in trace_data.page_errors[0].message

    assert "primary-btn" in trace_data.dom_classes
    assert "save-action" in trace_data.dom_classes
    assert "save" in trace_data.dom_ids
    assert "Save" in trace_data.dom_texts
    assert ("button", "Save") in trace_data.dom_roles
    assert ("button", "Confirm Order") in trace_data.dom_roles
    assert ("link", "Help") in trace_data.dom_roles
    assert ("button", "ShouldNotBeParsed") not in trace_data.dom_roles
    assert ("button", "AlsoIgnored") not in trace_data.dom_roles

    assert trace_data.has_iframe is True
    assert trace_data.nested_iframe_depth == 2
    assert "outer-box" in trace_data.iframe_ids
    assert "secret-field" in trace_data.iframe_ids
    assert "card-input" in trace_data.iframe_classes


def test_load_trace_data_handles_inline_error_context_and_corrupt_zip(tmp_path: Path) -> None:
    bad_zip = tmp_path / "bad.zip"
    bad_zip.write_bytes(b"not a zip archive")
    inline_md = '# Page snapshot\n\n```yaml\n- button "Save"\n```\n'
    raw = [
        {
            "name": "error-context",
            "body": base64.b64encode(inline_md.encode("utf-8")).decode("ascii"),
        }
    ]
    trace_data = load_trace_data(
        attachments={"trace": str(bad_zip)},
        report_path=tmp_path / "report.json",
        raw_attachments=raw,
    )
    assert trace_data.network_5xx == []
    assert trace_data.page_errors == []
    assert ("button", "Save") in trace_data.dom_roles


def test_parse_report_resolves_relative_trace_via_trace_dir(tmp_path: Path) -> None:
    case_dir = tmp_path / "results" / "my-test"
    case_dir.mkdir(parents=True)
    _build_trace_zip(case_dir / "trace.zip")
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "suites": [
                    {
                        "title": "a.spec.ts",
                        "file": "a.spec.ts",
                        "specs": [
                            {
                                "title": "fails after 502",
                                "file": "a.spec.ts",
                                "line": 3,
                                "tests": [
                                    {
                                        "status": "unexpected",
                                        "results": [
                                            {
                                                "status": "failed",
                                                "error": {"message": "assertion failed"},
                                                "attachments": [
                                                    {
                                                        "name": "trace",
                                                        "path": "my-test/trace.zip",
                                                    }
                                                ],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    failures = parse_report(report, trace_dir=tmp_path / "results")
    assert len(failures) == 1
    assert failures[0].trace_data.network_5xx[0].status == 502


def test_load_trace_data_extracts_4xx_and_dns_failures(tmp_path: Path) -> None:
    zip_path = tmp_path / "net_trace.zip"
    network_lines = [
        json.dumps(
            {
                "type": "resource-snapshot",
                "snapshot": {
                    "request": {"method": "POST", "url": "http://127.0.0.1/api/checkout"},
                    "response": {"status": 422},
                },
            }
        ),
        json.dumps(
            {
                "type": "resource-snapshot",
                "snapshot": {
                    "request": {"method": "GET", "url": "http://127.0.0.1/favicon.ico"},
                    "response": {"status": 404},
                },
            }
        ),
        json.dumps(
            {
                "type": "resource-snapshot",
                "snapshot": {
                    "request": {"method": "GET", "url": "https://missing.example.invalid/docs"},
                    "response": {"status": -1, "_failureText": "net::ERR_NAME_NOT_RESOLVED"},
                },
            }
        ),
    ]
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("1-trace.network", "\n".join(network_lines))

    trace_data = load_trace_data(
        attachments={"trace": str(zip_path)},
        report_path=tmp_path / "report.json",
    )
    assert len(trace_data.network_4xx) == 1
    assert trace_data.network_4xx[0].status == 422
    assert trace_data.network_4xx[0].method == "POST"
    assert len(trace_data.network_failures) == 1
    assert trace_data.network_failures[0].failure_text == "net::ERR_NAME_NOT_RESOLVED"
    assert "missing.example.invalid" in trace_data.network_failures[0].url

