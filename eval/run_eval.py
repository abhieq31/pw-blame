"""Evaluate pw-blame on in-sample v2, v3 (frozen vs post-fix), and unseen held-out v4."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pw_blame.classify import Diagnosis, classify
from pw_blame.parse import parse_report
from pw_blame.rules import apply_rules

REPO_ROOT = Path(__file__).resolve().parent.parent

# Recorded truly-unseen v3 score from commit f20e19e (before 4xx/DNS fixes in b2ed3b6).
_V3_FROZEN_NOTE = (
    "2/6 (33.3%) verdict accuracy, 1/6 (16.7%) primary aspect accuracy, "
    "1/6 (16.7%) multi-label recall (3 of 9 rows passed and dropped)"
)

# Concrete diagnoses for misses on v3 after general 4xx/DNS fixes (intentionally not patched).
_V3_MISS_EXPLANATIONS: dict[str, str] = {
    "clicks Checkout button from header": (
        "Taxonomy/rule disagreement (intentionally NOT patched): `rule_pointer_intercepted` "
        "maps `dialog`/`cookie`/`overlay` to `EXTERNAL` / `EXTERNAL_FACTORS` "
        "(`Application-native dynamic pop-ups`, matching ASE 2025 Table II), whereas "
        "`ground_truth_v3.csv` labeled it `TEST_BROKEN` / `WEB_APP_COMPLEXITY`."
    ),
    "displays upcoming billing deadline": (
        "Heuristics confuse a date bug with stale test data (intentionally NOT patched): "
        "`rule_test_data_specificity` fires whenever `Expected` contains a date token "
        "(`2025-06-15`), and `rule_business_assertion_defect` skips assertions containing dates. "
        "Without clock/app context, rules cannot tell a 1-day timezone formatting bug apart "
        "from a drifted hardcoded date."
    ),
    "clicks export button below archive list": (
        "Verdict matched (`TEST_BROKEN`), aspect missed (intentionally NOT patched): CSS "
        "`display: none` inside a hover-only menu surfaces as `element is not visible`, "
        "triggering `rule_interaction_readiness` (`TEST_SCRIPT_DESIGN`). Rules do not inspect "
        "CSS `:hover` rules or menu structure."
    ),
}

_V3_DROPPED_NOTES: dict[str, str] = {
    "adds a todo using Submit button": (
        "test locates `#todo-input` by ID, not by placeholder, so changing the placeholder passed."
    ),
    "saves notification preferences": (
        "test clicks `#save-settings` directly and never interacts with the renamed checkbox label."
    ),
    "applies coupon code on cart page": (
        "test only asserts `#coupon-status` equals `'Coupon applied'` "
        "and never checks `#cart-total`."
    ),
}

# Concrete diagnoses for misses on the truly unseen v4 run (frozen rules; zero post-hoc edits).
_V4_MISS_EXPLANATIONS: dict[str, str] = {
    "adds a todo using Submit button": (
        "Silent logic bug produces no diagnostic signal: the inverted length check "
        "(`text.length < 100`) drops the submission without throwing a JS error or failing "
        "any network request, leaving `#todo-status` empty. `Expected: \"Added: Buy milk\"` "
        "vs `Received: \"\"` matches no rule, so `pw-blame` honestly returns `UNKNOWN`."
    ),
    "clears completed todos via action class": (
        "Closed Shadow DOM hides the button from Playwright and trace snapshots: "
        "`attachShadow({ mode: 'closed' })` prevents the error message and snapshot from "
        "exposing any shadow-root cue, so the timeout reads as a generic missing locator "
        "and `pw-blame` honestly returns `UNKNOWN`."
    ),
}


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


@dataclass(frozen=True, slots=True)
class DatasetEval:
    truth_path: Path
    total_truth: int
    dropped_passing: list[TruthRow]
    eval_rows: list[EvalRow]
    verdict_correct: int
    aspect_correct: int
    recall_correct: int
    verdict_pairs: list[tuple[str, str]]
    aspect_pairs: list[tuple[str, str]]
    verdict_labels: list[str]
    aspect_labels: list[str]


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


def _passed_test_titles(report_path: Path) -> set[str]:
    """Return titles of tests with status == 'expected' directly from Playwright JSON."""
    data = json.loads(report_path.read_text(encoding="utf-8"))
    passed: set[str] = set()

    def _walk(suites: list[dict[str, Any]], parent_titles: list[str]) -> None:
        for suite in suites:
            suite_title = str(suite.get("title") or "")
            suite_file = str(suite.get("file") or "")
            next_titles = list(parent_titles)
            if suite_title and suite_title != suite_file and not (
                not parent_titles and suite_title.endswith((".spec.ts", ".spec.js", ".test.ts"))
            ):
                next_titles.append(suite_title)

            for spec in suite.get("specs", []):
                spec_title = str(spec.get("title") or "").strip()
                parts = [t.strip() for t in next_titles if t and t.strip()]
                if spec_title:
                    parts.append(spec_title)
                full_title = " > ".join(parts)
                for test in spec.get("tests", []):
                    if test.get("status") == "expected":
                        passed.add(full_title)

            _walk(suite.get("suites", []), next_titles)

    _walk(data.get("suites", []), [])
    return passed


def _evaluate_dataset(
    report_path: Path,
    truth_path: Path,
    trace_dir: Path | None,
    *,
    drop_passing: bool = False,
) -> DatasetEval:
    truth_rows = _load_truth(truth_path)
    passed_titles = _passed_test_titles(report_path) if drop_passing else set()
    failures = parse_report(report_path, trace_dir=trace_dir)
    diagnoses = {
        diag.failure.test_title: diag
        for diag in (classify(f, apply_rules(f)) for f in failures)
    }

    dropped_passing: list[TruthRow] = []
    eval_rows: list[EvalRow] = []
    for truth in truth_rows:
        diag = diagnoses.get(truth.test_name)
        if drop_passing and diag is None and truth.test_name in passed_titles:
            dropped_passing.append(truth)
            continue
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

    return DatasetEval(
        truth_path=truth_path,
        total_truth=len(truth_rows),
        dropped_passing=dropped_passing,
        eval_rows=eval_rows,
        verdict_correct=sum(1 for row in eval_rows if row.verdict_ok),
        aspect_correct=sum(1 for row in eval_rows if row.aspect_ok),
        recall_correct=sum(1 for row in eval_rows if row.any_label_aspect_ok),
        verdict_pairs=verdict_pairs,
        aspect_pairs=aspect_pairs,
        verdict_labels=verdict_labels,
        aspect_labels=aspect_labels,
    )


def _format_table_and_matrices(result: DatasetEval, *, heading_prefix: str = "##") -> list[str]:
    lines = [
        f"{heading_prefix} Per-Failure Results",
        "",
        "| Test | Expected Verdict | Pred Verdict | V | Expected Aspect | Pred Aspect | A | "
        "Label Recall | Category | Confidence | Evidence |",
        "| --- | --- | --- | :---: | --- | --- | :---: | :---: | --- | --- | --- |",
    ]

    for row in result.eval_rows:
        diag = row.diagnosis
        pred_v = diag.verdict.value if diag else "MISSING"
        pred_a = diag.primary_aspect.value if diag else "MISSING"
        pred_cat = diag.primary_category if diag else "—"
        conf = diag.confidence.value if diag else "—"
        ev = _escape_md(diag.evidence, limit=80) if diag else "Test not found in report"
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
            f"{heading_prefix} Verdict Confusion Matrix (rows = expected, cols = predicted)",
            "",
            _confusion_matrix_md(
                result.verdict_pairs, result.verdict_labels, "Expected \\ Predicted"
            ),
            "",
            f"{heading_prefix} Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)",
            "",
            _confusion_matrix_md(
                result.aspect_pairs, result.aspect_labels, "Expected \\ Predicted"
            ),
        ]
    )
    return lines


def _format_in_sample(result: DatasetEval, note: str) -> list[str]:
    total = len(result.eval_rows)
    v_pct = (result.verdict_correct / total * 100.0) if total else 0.0
    a_pct = (result.aspect_correct / total * 100.0) if total else 0.0
    r_pct = (result.recall_correct / total * 100.0) if total else 0.0

    lines = [
        "# Evaluation Results",
        "",
        "## In-sample results (`demo v2`)",
        "",
        f"- **Dataset:** `{result.truth_path.name}` ({total} seeded failures against demo app v2)",
        f"- **Verdict accuracy:** {result.verdict_correct}/{total} ({v_pct:.1f}%)",
        f"- **Primary paper-aspect accuracy:** {result.aspect_correct}/{total} ({a_pct:.1f}%)",
        f"- **Multi-label aspect recall:** {result.recall_correct}/{total} ({r_pct:.1f}%)",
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
        ]
    )
    lines.extend(_format_table_and_matrices(result, heading_prefix="###"))
    lines.extend(["", "### Misses & Analysis (`demo v2`)", ""])

    misses = [row for row in result.eval_rows if not (row.verdict_ok and row.aspect_ok)]
    if not misses:
        lines.append(
            f"No misses on this {total}-case synthetic benchmark. "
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
    return lines


def _format_v3_section(result: DatasetEval) -> list[str]:
    scored = len(result.eval_rows)
    v_pct = (result.verdict_correct / scored * 100.0) if scored else 0.0
    a_pct = (result.aspect_correct / scored * 100.0) if scored else 0.0
    r_pct = (result.recall_correct / scored * 100.0) if scored else 0.0

    lines = [
        "",
        "---",
        "",
        "## `demo v3` results (frozen unseen vs post-fix — NO LONGER UNSEEN)",
        "",
        f"- **Dataset:** `{result.truth_path.name}` "
        f"({result.total_truth} authored rows against demo app v3; "
        f"{len(result.dropped_passing)} passed and dropped; {scored} failing rows scored)",
        f"- **Frozen rules (truly unseen, commit `f20e19e`):** {_V3_FROZEN_NOTE}",
        f"- **After general 4xx + DNS fixes (commit `b2ed3b6`, NO LONGER UNSEEN):** "
        f"{result.verdict_correct}/{scored} ({v_pct:.1f}%) verdict accuracy, "
        f"{result.aspect_correct}/{scored} ({a_pct:.1f}%) primary aspect accuracy, "
        f"{result.recall_correct}/{scored} ({r_pct:.1f}%) multi-label recall",
        "- **Scope discipline:** only general HTTP 4xx and `net::ERR_NAME_NOT_RESOLVED` DNS "
        "handling were added; cookie overlay, timezone date, and hover-only menu rules were "
        "intentionally NOT patched.",
        "",
        "### Dropped rows (passed on v3)",
        "",
    ]
    if not result.dropped_passing:
        lines.append("None — all ground truth rows failed on v3.")
    else:
        for row in result.dropped_passing:
            reason = _V3_DROPPED_NOTES.get(
                row.test_name,
                "unmodified v1 test still passed despite the v3 change.",
            )
            lines.append(f"- **`{row.test_name}`** (`{row.note}`): dropped because the {reason}")

    lines.append("")
    lines.extend(_format_table_and_matrices(result, heading_prefix="###"))
    lines.extend(["", "### Remaining Misses & Analysis (`demo v3`, post-fix)", ""])

    misses = [row for row in result.eval_rows if not (row.verdict_ok and row.aspect_ok)]
    if not misses:
        lines.append("No misses on the scored v3 failures.")
    else:
        for row in misses:
            diag = row.diagnosis
            pred_v = diag.verdict.value if diag else "MISSING"
            pred_a = diag.primary_aspect.value if diag else "MISSING"
            ev = diag.evidence if diag else "missing from report_v3.json"
            why = _V3_MISS_EXPLANATIONS.get(
                row.truth.test_name,
                f"Ground truth note: {row.truth.note}.",
            )
            lines.append(
                f"- **`{row.truth.test_name}`**: expected `{row.truth.expected_verdict}` / "
                f"`{row.truth.expected_aspect}`, got `{pred_v}` / `{pred_a}`. "
                f"Evidence seen: `{_escape_md(ev, limit=120)}`. {why}"
            )
    return lines


def _format_v4_held_out(result: DatasetEval) -> list[str]:
    scored = len(result.eval_rows)
    v_pct = (result.verdict_correct / scored * 100.0) if scored else 0.0
    a_pct = (result.aspect_correct / scored * 100.0) if scored else 0.0
    r_pct = (result.recall_correct / scored * 100.0) if scored else 0.0

    lines = [
        "",
        "---",
        "",
        "## Held-out (unseen) results (`demo v4`)",
        "",
        f"- **Dataset:** `{result.truth_path.name}` "
        f"({result.total_truth} authored rows against demo app v4; "
        f"{len(result.dropped_passing)} passed and dropped; {scored} failing rows scored)",
        f"- **Verdict accuracy:** {result.verdict_correct}/{scored} ({v_pct:.1f}%)",
        f"- **Primary paper-aspect accuracy:** {result.aspect_correct}/{scored} ({a_pct:.1f}%)",
        f"- **Multi-label aspect recall:** {result.recall_correct}/{scored} ({r_pct:.1f}%)",
        "- **Frozen analyzer:** `demo/ground_truth_v4.csv` and `--version=v4` were written "
        "after commit `b2ed3b6` with `pw_blame/rules.py`, `pw_blame/classify.py`, "
        "`pw_blame/parse.py`, and `demo/tests/todo-checkout.spec.ts` completely untouched.",
        "",
        "### Dropped rows (passed on v4)",
        "",
    ]
    if not result.dropped_passing:
        lines.append("None — all 10 ground truth rows failed on v4.")
    else:
        for row in result.dropped_passing:
            lines.append(
                f"- **`{row.test_name}`** (`{row.note}`): dropped because the unmodified v1 "
                "test passed on v4."
            )

    lines.append("")
    lines.extend(_format_table_and_matrices(result, heading_prefix="###"))
    lines.extend(["", "### Misses & Analysis (Held-out v4)", ""])

    misses = [row for row in result.eval_rows if not (row.verdict_ok and row.aspect_ok)]
    if not misses:
        lines.append("No misses on the scored held-out v4 failures.")
    else:
        for row in misses:
            diag = row.diagnosis
            pred_v = diag.verdict.value if diag else "MISSING"
            pred_a = diag.primary_aspect.value if diag else "MISSING"
            ev = diag.evidence if diag else "missing from report_v4.json"
            why = _V4_MISS_EXPLANATIONS.get(
                row.truth.test_name,
                f"Ground truth note: {row.truth.note}.",
            )
            lines.append(
                f"- **`{row.truth.test_name}`**: expected `{row.truth.expected_verdict}` / "
                f"`{row.truth.expected_aspect}`, got `{pred_v}` / `{pred_a}`. "
                f"Evidence seen: `{_escape_md(ev, limit=120)}`. {why}"
            )
    return lines


def run_evaluation(
    report_path: Path,
    truth_path: Path,
    trace_dir: Path | None,
    out_path: Path,
    note: str = "",
    *,
    report_v3_path: Path | None = None,
    truth_v3_path: Path | None = None,
    trace_dir_v3: Path | None = None,
    report_v4_path: Path | None = None,
    truth_v4_path: Path | None = None,
    trace_dir_v4: Path | None = None,
) -> str:
    v2_result = _evaluate_dataset(report_path, truth_path, trace_dir, drop_passing=False)
    lines = _format_in_sample(v2_result, note=note)

    if (
        report_v3_path is not None
        and truth_v3_path is not None
        and report_v3_path.exists()
        and truth_v3_path.exists()
    ):
        v3_result = _evaluate_dataset(
            report_v3_path,
            truth_v3_path,
            trace_dir_v3 if (trace_dir_v3 is not None and trace_dir_v3.exists()) else None,
            drop_passing=True,
        )
        lines.extend(_format_v3_section(v3_result))

    if (
        report_v4_path is not None
        and truth_v4_path is not None
        and report_v4_path.exists()
        and truth_v4_path.exists()
    ):
        v4_result = _evaluate_dataset(
            report_v4_path,
            truth_v4_path,
            trace_dir_v4 if (trace_dir_v4 is not None and trace_dir_v4.exists()) else None,
            drop_passing=True,
        )
        lines.extend(_format_v4_held_out(v4_result))

    markdown = "\n".join(lines) + "\n"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(markdown, encoding="utf-8")
    return markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate pw-blame on v2, v3, and unseen v4 sets")
    parser.add_argument("--report", type=Path, default=REPO_ROOT / "demo" / "report.json")
    parser.add_argument("--truth", type=Path, default=REPO_ROOT / "demo" / "ground_truth.csv")
    parser.add_argument("--trace-dir", type=Path, default=REPO_ROOT / "demo" / "test-results")
    parser.add_argument("--report-v3", type=Path, default=REPO_ROOT / "demo" / "report_v3.json")
    parser.add_argument(
        "--truth-v3", type=Path, default=REPO_ROOT / "demo" / "ground_truth_v3.csv"
    )
    parser.add_argument(
        "--trace-dir-v3", type=Path, default=REPO_ROOT / "demo" / "test-results-v3"
    )
    parser.add_argument("--report-v4", type=Path, default=REPO_ROOT / "demo" / "report_v4.json")
    parser.add_argument(
        "--truth-v4", type=Path, default=REPO_ROOT / "demo" / "ground_truth_v4.csv"
    )
    parser.add_argument(
        "--trace-dir-v4", type=Path, default=REPO_ROOT / "demo" / "test-results-v4"
    )
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "eval" / "RESULTS.md")
    parser.add_argument(
        "--note",
        type=str,
        default=(
            "Post-trace run (trace.zip + error-context.md enabled; "
            "improved from 10/14 [71.4%] pre-trace baseline)"
        ),
    )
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
        report_v3_path=args.report_v3,
        truth_v3_path=args.truth_v3,
        trace_dir_v3=args.trace_dir_v3,
        report_v4_path=args.report_v4,
        truth_v4_path=args.truth_v4,
        trace_dir_v4=args.trace_dir_v4,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
