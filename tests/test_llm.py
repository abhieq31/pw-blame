"""Unit tests for optional Gemini explanation helper (pw_blame.llm)."""

from __future__ import annotations

import builtins
import sys
import types
from pathlib import Path

from pw_blame.classify import classify
from pw_blame.cli import main
from pw_blame.llm import build_prompt, explain_diagnosis
from pw_blame.parse import parse_report
from pw_blame.rules import apply_rules

FIXTURES = Path(__file__).parent / "fixtures"


def _sample_diagnosis():
    failure = parse_report(FIXTURES / "strict_mode_violation.json")[0]
    return classify(failure, apply_rules(failure))


def test_explain_noop_when_api_key_unset(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    diag = _sample_diagnosis()
    assert explain_diagnosis(diag) is None


def test_cli_explain_without_api_key_prints_notice_and_exits_zero(monkeypatch, capsys) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    rc = main([str(FIXTURES / "strict_mode_violation.json"), "--explain"])
    assert rc == 0
    assert "GEMINI_API_KEY is not set" in capsys.readouterr().err


def test_explain_handles_missing_google_genai(monkeypatch, capsys) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "google", None)
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "google":
            raise ImportError("No module named 'google'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    diag = _sample_diagnosis()
    assert explain_diagnosis(diag) is None
    assert "pw-blame[llm]" in capsys.readouterr().err


def test_build_prompt_minimal_and_verdict_unchanged(monkeypatch) -> None:
    diag = _sample_diagnosis()
    orig_verdict = diag.verdict
    orig_labels = list(diag.labels)

    prompt = build_prompt(diag)
    assert diag.failure.error_message in prompt
    assert (diag.failure.failed_step or "") in prompt
    assert (diag.failure.locator or "") in prompt
    assert "DOM element redundancy" in prompt
    # Ensure stdout/stderr dumps are not leaked into the prompt.
    assert "opening page" not in prompt
    assert "warning line" not in prompt

    captured: dict[str, object] = {}

    class FakeModels:
        def generate_content(self, *, model: str, contents: str):
            captured["model"] = model
            captured["contents"] = contents
            return types.SimpleNamespace(text="Explanation line.\nPatch suggestion.")

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            captured["api_key"] = api_key
            self.models = FakeModels()

    fake_google = types.ModuleType("google")
    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = FakeClient  # type: ignore[attr-defined]
    fake_google.genai = fake_genai  # type: ignore[attr-defined]

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setenv("PW_BLAME_GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    suggestion = explain_diagnosis(diag)
    assert suggestion == "Explanation line.\nPatch suggestion."
    assert captured["api_key"] == "dummy-key"
    assert captured["model"] == "gemini-2.5-flash"
    assert captured["contents"] == prompt
    assert diag.verdict == orig_verdict
    assert diag.labels == orig_labels
