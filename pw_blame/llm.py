"""Optional Gemini explanation helper. Never overrides deterministic rule verdicts."""

from __future__ import annotations

import os
import sys

from pw_blame.classify import Diagnosis, Verdict

DEFAULT_MODEL = "gemini-2.5-flash"


def build_prompt(diagnosis: Diagnosis) -> str:
    """Build a minimal diagnostic prompt using only error, step, locator, and rule labels."""
    label_lines = [
        f"- {label.aspect.value} / {label.category}: {label.evidence}"
        for label in diagnosis.labels
    ]
    labels_text = "\n".join(label_lines) if label_lines else "- None (UNKNOWN)"
    action_request = (
        "propose a short bug-report summary"
        if diagnosis.verdict == Verdict.APP_DEFECT
        else "propose a concise Playwright test patch"
    )
    return (
        "You are assisting a developer triaging a failing Playwright test.\n"
        "Respond with a 2-line explanation of the failure and "
        f"{action_request}.\n\n"
        f"Error: {diagnosis.failure.error_message}\n"
        f"Failing step: {diagnosis.failure.failed_step or 'N/A'}\n"
        f"Locator: {diagnosis.failure.locator or 'N/A'}\n"
        "Rule labels and evidence:\n"
        f"{labels_text}\n"
    )


def explain_diagnosis(diagnosis: Diagnosis) -> str | None:
    """Ask Gemini for an optional explanation; return None if disabled or unavailable."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    try:
        from google import genai  # type: ignore[import-not-found]
    except ImportError:
        print(
            "pw-blame: --explain skipped (install optional extra: pip install 'pw-blame[llm]').",
            file=sys.stderr,
        )
        return None

    model = os.environ.get("PW_BLAME_GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    prompt = build_prompt(diagnosis)
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
    except Exception as exc:
        print(f"pw-blame: LLM explanation skipped ({exc}).", file=sys.stderr)
        return None

    text = getattr(response, "text", None)
    return text.strip() if isinstance(text, str) and text.strip() else None
