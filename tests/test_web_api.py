"""Unit tests for the Vercel web API handler logic (api/triage.py)."""

from __future__ import annotations

import base64
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.triage import triage_payload  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "fixtures"
SAMPLES = REPO_ROOT / "public" / "samples"


def test_report_mode_with_fixture_and_uploaded_trace() -> None:
    report = json.loads((FIXTURES / "strict_mode_violation.json").read_text(encoding="utf-8"))
    result = triage_payload({"mode": "report", "report": report})
    assert result["summary"]["total"] == 1
    assert result["results"][0]["verdict"] == "TEST_BROKEN"
    assert result["results"][0]["primary_category"] == "DOM element redundancy"
    assert "## pw-blame Triage Report" in result["markdown"]

    # Verify uploaded base64 trace.zip enriches a failure lacking local trace files.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "1-trace.network",
            json.dumps(
                {
                    "type": "resource-snapshot",
                    "snapshot": {
                        "request": {"method": "POST", "url": "https://example.test/api/pay"},
                        "response": {"status": 500},
                    },
                }
            ),
        )
    simple_report = {
        "suites": [
            {
                "title": "pay.spec.ts",
                "file": "pay.spec.ts",
                "specs": [
                    {
                        "title": "submits payment",
                        "file": "pay.spec.ts",
                        "line": 3,
                        "tests": [
                            {
                                "status": "unexpected",
                                "results": [
                                    {
                                        "status": "failed",
                                        "error": {"message": "Expected placed, received failed"},
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    enriched = triage_payload(
        {
            "mode": "report",
            "report": simple_report,
            "trace_zip_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
        }
    )
    assert enriched["results"][0]["verdict"] == "APP_DEFECT"
    assert "500" in enriched["results"][0]["evidence"]


def test_failures_mode_with_exported_demo_samples() -> None:
    v2 = json.loads((SAMPLES / "v2.json").read_text(encoding="utf-8"))
    res_v2 = triage_payload({"mode": "failures", "failures": v2["failures"]})
    assert res_v2["summary"]["total"] == 14
    assert res_v2["summary"]["by_verdict"] == {
        "APP_DEFECT": 3,
        "EXTERNAL": 1,
        "FRAMEWORK_LIMIT": 1,
        "TEST_BROKEN": 9,
    }

    v3 = json.loads((SAMPLES / "v3.json").read_text(encoding="utf-8"))
    res_v3 = triage_payload({"mode": "failures", "failures": v3["failures"]})
    assert res_v3["summary"]["total"] == 6
    assert res_v3["summary"]["by_verdict"] == {
        "APP_DEFECT": 2,
        "EXTERNAL": 2,
        "TEST_BROKEN": 2,
    }

    v4 = json.loads((SAMPLES / "v4.json").read_text(encoding="utf-8"))
    res_v4 = triage_payload({"mode": "failures", "failures": v4["failures"]})
    assert res_v4["summary"]["total"] == 10
    assert res_v4["summary"]["by_verdict"]["UNKNOWN"] == 2
    assert res_v4["summary"]["by_verdict"]["APP_DEFECT"] == 4


def test_snippet_mode_422_dns_and_unknown() -> None:
    res_422 = triage_payload(
        {
            "mode": "snippet",
            "test_title": "checkout api",
            "error_message": "Expected substring: 'placed'\nReceived: 'Checkout failed'",
            "http_status": 422,
            "http_url": "https://example.test/api/checkout",
        }
    )
    assert res_422["results"][0]["verdict"] == "APP_DEFECT"
    assert res_422["results"][0]["primary_category"] == "HTTP 4xx error"

    res_dns = triage_payload(
        {
            "mode": "snippet",
            "test_title": "help popup",
            "error_message": "expect(locator).toBeVisible() failed",
            "dns_error": "net::ERR_NAME_NOT_RESOLVED",
            "http_url": "https://missing.example.invalid/docs",
        }
    )
    assert res_dns["results"][0]["verdict"] == "EXTERNAL"

    res_unknown = triage_payload(
        {
            "mode": "snippet",
            "error_message": "CustomError: widget handshake aborted",
        }
    )
    assert res_unknown["results"][0]["verdict"] == "UNKNOWN"


def test_invalid_mode_and_missing_fields_raise() -> None:
    with pytest.raises(ValueError, match="Unsupported mode"):
        triage_payload({"mode": "bogus"})
    with pytest.raises(ValueError, match="Missing 'error_message'"):
        triage_payload({"mode": "snippet"})
    with pytest.raises(ValueError, match="Missing 'report'"):
        triage_payload({"mode": "report"})
