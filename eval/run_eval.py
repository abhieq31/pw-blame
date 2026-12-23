"""Evaluate pw-blame against demo/ground_truth.csv and write eval/RESULTS.md."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from pw_blame.classify import Diagnosis, classify
from pw_blame.parse import parse_report
from pw_blame.rules import apply_rules

REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True, slots=True)
class TruthRow:
    test_name: str
    expected_aspect: str
    expected_verdict: str
    note: str


@dataclass(frozen=True, slots=True)
class EvalRow:
    truth: TruthRow
    diagnosis: Diagnosis | None
    verdict_ok: bool
    aspect_ok: bool
    any_label_aspect_ok: bool


def _escape_md(text: str, limit: int = 100) -> str:
    clean = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    if len(clean) > limit:
        clean = clean[: limit - 3] + "..."
    return clean.replace("|", "\\|")


def _confusion_matrix_md(
    pairs: list[tuple[str, str]],
    labels: list[str],
    row_header: str,
) -> str:
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for expected, predicted in pairs:
        counts[expected][predicted] += 1

    header = f"| {row_header} | " + " | ".join(labels) + " |"
    sep = "| --- | " + " | ".join("---" for _ in labels) + " |"
    lines = [header, sep]
    for exp in labels:
        row_vals = [str(counts[exp][pred]) for pred in labels]
        lines.append(f"| {exp} | " + " | ".join(row_vals) + " |")
    return "\n".join(lines)


def _load_truth(path: Path) -> list[TruthRow]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [
            TruthRow(
                test_name=row["test_name"].strip(),
                expected_aspect=row["expected_aspect"].strip(),
                expected_verdict=row["expected_verdict"].strip(),
                note=row.get("note", "").strip(),
            )
            for row in reader
        ]


def run_evaluation(
    report_path: Path,
    truth_path: Path,
    trace_dir: Path | None,
    out_path: Path,
    note: str = "",
) -> str:
    truth_rows = _load_truth(truth_path)
    failures = parse_report(report_path, trace_dir=trace_dir)
    diagnoses = {
        diag.failure.test_title: diag
        for diag in (classify(f, apply_rules(f)) for f in failures)
    }

    eval_rows: list[EvalRow] = []
    for truth in truth_rows:
        diag = diagnoses.get(truth.test_name)
        if diag is None:
            eval_rows.append(
                EvalRow(
                    truth=truth,
                    diagnosis=None,
                    verdict_ok=False,
                    aspect_ok=False,
                    any_label_aspect_ok=False,
                )
            )
            continue
        all_aspects = {label.aspect.value for label in diag.labels}
        eval_rows.append(
            EvalRow(
                truth=truth,
                diagnosis=diag,
                verdict_ok=diag.verdict.value == truth.expected_verdict,
                aspect_ok=diag.primary_aspect.value == truth.expected_aspect,
                any_label_aspect_ok=truth.expected_aspect in all_aspects,
            )
        )

    total = len(eval_rows)
    verdict_correct = sum(1 for row in eval_rows if row.verdict_ok)
    aspect_correct = sum(1 for row in eval_rows if row.aspect_ok)
    recall_correct = sum(1 for row in eval_rows if row.any_label_aspect_ok)

    verdict_pairs = [
        (r.truth.expected_verdict, r.diagnosis.verdict.value if r.diagnosis else "MISSING")
        for r in eval_rows
    ]
    aspect_pairs = [
        (
            r.truth.expected_aspect,
            r.diagnosis.primary_aspect.value if r.diagnosis else "MISSING",
        )
        for r in eval_rows
    ]

    verdict_order = ["TEST_BROKEN", "APP_DEFECT", "FRAMEWORK_LIMIT", "EXTERNAL", "UNKNOWN"]
    verdict_labels = [
        label for label in verdict_order if any(label in pair for pair in verdict_pairs)
    ]
    if any(pred == "MISSING" for _, pred in verdict_pairs):
        verdict_labels.append("MISSING")

    aspect_order = [
        "TEST_SCRIPT_DESIGN",
        "WEB_APP_COMPLEXITY",
        "AUTOMATION_FRAMEWORK",
        "EXTERNAL_FACTORS",
        "APP_DEFECT",
        "UNKNOWN",
    ]
    aspect_labels = [
        label for label in aspect_order if any(label in pair for pair in aspect_pairs)
    ]
    if any(pred == "MISSING" for _, pred in aspect_pairs):
        aspect_labels.append("MISSING")

    v_pct = (verdict_correct / total * 100.0) if total else 0.0
    a_pct = (aspect_correct / total * 100.0) if total else 0.0
    r_pct = (recall_correct / total * 100.0) if total else 0.0

    lines = [
        "# Evaluation Results",
        "",
        "## Summary",
        "",
        f"- **Dataset:** `{truth_path.name}` ({total} seeded failures against demo app v2)",
        f"- **Verdict accuracy:** {verdict_correct}/{total} ({v_pct:.1f}%)",
        f"- **Primary paper-aspect accuracy:** {aspect_correct}/{total} ({a_pct:.1f}%)",
        f"- **Multi-label aspect recall:** {recall_correct}/{total} ({r_pct:.1f}%)",
    ]
    if note:
        lines.append(f"- **Run context:** {note}")

    lines.extend(
        [
            "",
            "> **Methodology note:** `demo/ground_truth.csv` was written before "
            "`pw_blame/rules.py` or this evaluator existed (commit `de4301c`). "
            "Rules use generic Playwright signatures, fuzzy matching, and trace events "
            "without demo-specific string constants.",
            "",
            "## Per-Failure Results",
            "",
            "| Test | Expected Verdict | Pred Verdict | V | Expected Aspect | Pred Aspect | A | "
            "Label Recall | Category | Confidence | Evidence |",
            "| --- | --- | --- | :---: | --- | --- | :---: | :---: | --- | --- | --- |",
        ]
    )

    for row in eval_rows:
        diag = row.diagnosis
        pred_v = diag.verdict.value if diag else "MISSING"
        pred_a = diag.primary_aspect.value if diag else "MISSING"
        pred_cat = diag.primary_category if diag else "—"
        conf = diag.confidence.value if diag else "—"
        ev = _escape_md(diag.evidence, limit=80) if diag else "Test not found in report.json"
        v_mark = "✓" if row.verdict_ok else "✗"
        a_mark = "✓" if row.aspect_ok else "✗"
        r_mark = "✓" if row.any_label_aspect_ok else "✗"
        lines.append(
            f"| {_escape_md(row.truth.test_name, limit=60)} | {row.truth.expected_verdict} "
            f"| {pred_v} | {v_mark} | {row.truth.expected_aspect} | {pred_a} | {a_mark} "
            f"| {r_mark} | {_escape_md(pred_cat, limit=40)} | {conf} | {ev} |"
        )

    lines.extend(
        [
            "",
            "## Verdict Confusion Matrix (rows = expected, cols = predicted)",
            "",
            _confusion_matrix_md(verdict_pairs, verdict_labels, "Expected \\ Predicted"),
            "",
            "## Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)",
            "",
            _confusion_matrix_md(aspect_pairs, aspect_labels, "Expected \\ Predicted"),
            "",
            "## Misses & Analysis",
            "",
        ]
    )

    misses = [row for row in eval_rows if not (row.verdict_ok and row.aspect_ok)]
    if not misses:
        lines.append(
            "No misses on this 14-case synthetic benchmark. "
            "That does **not** mean `pw-blame` generalizes perfectly: real industrial suites "
            "contain compound failures, custom error wrappers, and domain-specific assertions "
            "not represented here."
        )
    else:
        for row in misses:
            diag = row.diagnosis
            pred_v = diag.verdict.value if diag else "MISSING"
            pred_a = diag.primary_aspect.value if diag else "MISSING"
            ev = diag.evidence if diag else "missing from report.json"
            lines.append(
                f"- **`{row.truth.test_name}`**: expected `{row.truth.expected_verdict}` / "
                f"`{row.truth.expected_aspect}`, got `{pred_v}` / `{pred_a}`. "
                f"Ground truth note: {row.truth.note}. "
                f"Evidence seen: `{_escape_md(ev, limit=120)}`."
            )

    markdown = "\n".join(lines) + "\n"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(markdown, encoding="utf-8")
    return markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate pw-blame on ground_truth.csv")
    parser.add_argument("--report", type=Path, default=REPO_ROOT / "demo" / "report.json")
    parser.add_argument("--truth", type=Path, default=REPO_ROOT / "demo" / "ground_truth.csv")
    parser.add_argument("--trace-dir", type=Path, default=REPO_ROOT / "demo" / "test-results")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "eval" / "RESULTS.md")
    parser.add_argument("--note", type=str, default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    trace_dir = args.trace_dir if args.trace_dir.exists() else None
    markdown = run_evaluation(
        report_path=args.report,
        truth_path=args.truth,
        trace_dir=trace_dir,
        out_path=args.out,
        note=args.note,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
