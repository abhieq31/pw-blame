"""Unit tests for pw_blame.cli."""

from __future__ import annotations

import json
from pathlib import Path

from pw_blame.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_cli_empty_report_exits_zero(capsys) -> None:
    rc = main([str(FIXTURES / "empty_report.json")])
    assert rc == 0
    assert "No failures found." in capsys.readouterr().out


def test_cli_writes_markdown_and_json_and_exits_zero(tmp_path: Path, capsys) -> None:
    md_out = tmp_path / "out.md"
    json_out = tmp_path / "out.json"
    rc = main(
        [
            str(FIXTURES / "app_defects.json"),
            "--md",
            str(md_out),
            "--json",
            str(json_out),
        ]
    )
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "APP_DEFECT" in stdout
    assert md_out.exists()
    assert "## pw-blame Triage Report" in md_out.read_text(encoding="utf-8")

    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data["summary"]["total"] == 3
    assert data["summary"]["by_verdict"] == {"APP_DEFECT": 3}
