"""Terminal table, PR-comment Markdown, and JSON renderers for pw-blame."""

from __future__ import annotations

import json
from collections import Counter
from io import StringIO

from rich.console import Console
from rich.table import Table

from pw_blame.classify import Diagnosis, Verdict

_VERDICT_STYLES = {
    Verdict.APP_DEFECT: "bold red",
    Verdict.TEST_BROKEN: "bold yellow",
    Verdict.FRAMEWORK_LIMIT: "bold magenta",
    Verdict.EXTERNAL: "bold cyan",
    Verdict.UNKNOWN: "dim",
}


def _one_line(text: str, limit: int | None = None) -> str:
    collapsed = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    if limit is not None and len(collapsed) > limit:
        return collapsed[: limit - 3] + "..."
    return collapsed


def _md_cell(text: str, limit: int | None = None) -> str:
    return _one_line(text, limit=limit).replace("|", "\\|")


def _summary_counts(diagnoses: list[Diagnosis]) -> dict[str, object]:
    by_verdict = Counter(diag.verdict.value for diag in diagnoses)
    by_aspect = Counter(diag.primary_aspect.value for diag in diagnoses)
    flaky_count = sum(1 for diag in diagnoses if diag.flaky)
    return {
        "total": len(diagnoses),
        "flaky": flaky_count,
        "by_verdict": dict(sorted(by_verdict.items())),
        "by_aspect": dict(sorted(by_aspect.items())),
    }


def render_terminal_table(diagnoses: list[Diagnosis], console: Console | None = None) -> str:
    """Render triage results as a Rich terminal table (and optional LLM suggestions)."""
    buffer = StringIO()
    target = console or Console(file=buffer, width=160, force_terminal=False)
    if not diagnoses:
        target.print("No failures found.")
        return buffer.getvalue()

    table = Table(title="pw-blame triage report", show_lines=True, header_style="bold")
    table.add_column("test", style="bold", max_width=32)
    table.add_column("verdict", no_wrap=True)
    table.add_column("category (paper aspect)", max_width=34)
    table.add_column("confidence", no_wrap=True)
    table.add_column("evidence", max_width=40)
    table.add_column("fix", max_width=40)

    for diag in diagnoses:
        style = _VERDICT_STYLES.get(diag.verdict, "")
        verdict_text = f"[{style}]{diag.verdict.value}[/{style}]"
        if diag.flaky:
            verdict_text += " [bold blue][FLAKY][/bold blue]"
        category_text = f"{diag.primary_category} ({diag.primary_aspect.display_name})"
        table.add_row(
            _one_line(diag.failure.test_title),
            verdict_text,
            category_text,
            diag.confidence.value,
            _one_line(diag.evidence, limit=100),
            _one_line(diag.suggested_fix, limit=120),
        )

    target.print(table)

    summary = _summary_counts(diagnoses)
    by_verdict = summary["by_verdict"]
    parts = [f"{k}: {v}" for k, v in by_verdict.items()]  # type: ignore[attr-defined]
    flaky_note = f" | flaky: {summary['flaky']}" if summary["flaky"] else ""
    target.print(f"Summary ({summary['total']} failures{flaky_note}): " + ", ".join(parts))

    explained = [diag for diag in diagnoses if diag.llm_explanation]
    if explained:
        target.print("\n[bold]LLM suggestion[/bold] (optional; never overrides rule verdicts):")
        for diag in explained:
            target.print(f"\n• {diag.failure.test_title} [rule verdict: {diag.verdict.value}]")
            target.print(f"  {diag.llm_explanation}")

    return buffer.getvalue()


def render_markdown(diagnoses: list[Diagnosis]) -> str:
    """Render triage results as a Markdown summary suitable for a PR comment."""
    if not diagnoses:
        return "## pw-blame Triage Report\n\nNo failures found.\n"

    summary = _summary_counts(diagnoses)
    by_verdict: dict[str, int] = summary["by_verdict"]  # type: ignore[assignment]
    summary_bits = [f"**{key}**: {count}" for key, count in by_verdict.items()]
    if summary["flaky"]:
        summary_bits.append(f"**FLAKY**: {summary['flaky']}")

    lines = [
        "## pw-blame Triage Report",
        "",
        f"Triaged **{summary['total']}** failure(s) — " + " · ".join(summary_bits),
        "",
        "| Test | Verdict | Category (Aspect) | Confidence | Evidence | Fix |",
        "| --- | --- | --- | --- | --- | --- |",
    ]

    for diag in diagnoses:
        verdict = f"{diag.verdict.value} `[FLAKY]`" if diag.flaky else diag.verdict.value
        cat_aspect = f"{diag.primary_category} ({diag.primary_aspect.display_name})"
        lines.append(
            f"| {_md_cell(diag.failure.test_title)} "
            f"| {verdict} "
            f"| {_md_cell(cat_aspect)} "
            f"| {diag.confidence.value} "
            f"| {_md_cell(diag.evidence, limit=120)} "
            f"| {_md_cell(diag.suggested_fix, limit=140)} |"
        )

    lines.extend(
        [
            "",
            "<details>",
            "<summary>All matched labels & evidence</summary>",
            "",
        ]
    )
    for diag in diagnoses:
        lines.append(f"- **{_one_line(diag.failure.test_title)}** (`{diag.verdict.value}`)")
        if not diag.labels:
            lines.append("  - No rule matched (`UNKNOWN`).")
        else:
            for label in diag.labels:
                lines.append(
                    f"  - `{label.aspect.value}` / {label.category} "
                    f"(rule `{label.rule_name}`, weight={label.weight}, signals={label.signals}): "
                    f"{_one_line(label.evidence)}"
                )
    lines.extend(["", "</details>"])

    explained = [diag for diag in diagnoses if diag.llm_explanation]
    if explained:
        lines.extend(["", "### LLM suggestion", ""])
        lines.append(
            "_Optional explanation generated from diagnostic context only. "
            "Rule verdicts above remain authoritative._"
        )
        for diag in explained:
            lines.append(
                f"\n#### {_one_line(diag.failure.test_title)} (`{diag.verdict.value}`)\n"
            )
            lines.append(diag.llm_explanation or "")

    return "\n".join(lines) + "\n"


def render_json(diagnoses: list[Diagnosis]) -> str:
    """Render triage results as structured JSON."""
    payload = {
        "summary": _summary_counts(diagnoses),
        "results": [
            {
                "test_title": diag.failure.test_title,
                "file": diag.failure.file,
                "line": diag.failure.line,
                "verdict": diag.verdict.value,
                "primary_aspect": diag.primary_aspect.value,
                "primary_aspect_display": diag.primary_aspect.display_name,
                "primary_category": diag.primary_category,
                "confidence": diag.confidence.value,
                "flaky": diag.flaky,
                "retries": diag.failure.retries,
                "locator": diag.failure.locator,
                "failed_step": diag.failure.failed_step,
                "evidence": diag.evidence,
                "suggested_fix": diag.suggested_fix,
                "labels": [
                    {
                        "rule_name": label.rule_name,
                        "aspect": label.aspect.value,
                        "category": label.category,
                        "evidence": label.evidence,
                        "suggested_fix": label.suggested_fix,
                        "weight": label.weight,
                        "signals": label.signals,
                    }
                    for label in diag.labels
                ],
                "llm_explanation": diag.llm_explanation,
            }
            for diag in diagnoses
        ],
    }
    return json.dumps(payload, indent=2) + "\n"
