# pw-blame

A Playwright test fails in CI: **do you fix the test, or file a bug?**
`pw-blame` reads a Playwright JSON report (and optional `trace.zip` / `error-context.md` artifacts) and assigns a deterministic, evidence-backed blame verdict for every failure.
Rules run first and explain themselves; an optional Gemini `--explain` mode only adds commentary and never overrides a rule verdict.

**Live web demo:** https://pages.abhieq31.com/pw-blame (runs the Python rules engine via Vercel Functions — try the `v2`/`v3`/`v4` runs, upload a `report.json` + `trace.zip`, or paste an error snippet).

## Research basis

`pw-blame` implements the failure taxonomy from Table II of Zhang, Yao, Ding, Liao, and Shang (ASE 2025), *"Who's to Blame? Rethinking the Brittleness of Automated Web GUI Testing from a Pragmatic Perspective"* — [PDF](https://ece.uwaterloo.ca/~wshang/pubs/HAONAN_ASE_25.pdf) · [DOI](https://doi.org/10.1109/ase63991.2025.00251).

- **Borrowed from the paper (Table II, multi-label):**
  1. **Automation framework** (`FRAMEWORK_LIMIT`): element location limits, wait behavior, scrolling behavior.
  2. **Test script design** (`TEST_BROKEN`): element locator design, test data specificity, alignment with application logic, interaction readiness, cross-window/tab interaction.
  3. **Web app complexity** (`TEST_BROKEN`): incidental GUI updates, deep shadow DOM, DOM element redundancy, complex iframe structure.
  4. **External factors** (`EXTERNAL`): application-native dynamic pop-ups, third-party content.
- **Added by `pw-blame` (not in the paper):**
  5. **App defect** (`APP_DEFECT`): HTTP 5xx server responses, uncaught browser `pageerror` exceptions, and wrong business results (element rendered, value wrong).

## 30-second quickstart

```bash
pip install -e .
pw-blame demo/report.json
```

Optional flags:

```bash
pw-blame report.json \
  --trace-dir test-results \
  --md triage.md \
  --json triage.json \
  --explain   # optional; uses GEMINI_API_KEY + `pip install -e ".[llm]"`, never overrides rules
```

Exit code is always `0` on valid reports (`pw-blame` is a triage tool, not a CI gate). Flaky tests that fail then pass on retry are flagged separately as `[FLAKY]`, never as a verdict.

To reproduce the controlled v1 → v2 demo run:

```bash
cd demo && npm install
APP_VERSION=v1 npx playwright test   # 14/14 pass
APP_VERSION=v2 npx playwright test   # 14/14 fail (expected; emits report.json + test-results/)
APP_VERSION=v3 npx playwright test   # 6/14 fail on v3 (emits report_v3.json + test-results-v3/)
APP_VERSION=v4 npx playwright test   # 10/14 fail on unseen v4 (emits report_v4.json + test-results-v4/)
cd .. && python eval/run_eval.py
```

## Sample output

Excerpt from running `COLUMNS=150 pw-blame demo/report.json` against the demo v2 failure report:

```text
                                                                pw-blame triage report
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ test                       ┃ verdict         ┃ category (paper aspect)     ┃ confidence ┃ evidence                   ┃ fix                         ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ adds a todo using Submit   │ TEST_BROKEN     │ Incidental GUI update (Web  │ high       │ Role 'button' name         │ Use getByRole('button', {   │
│ button                     │                 │ app complexity)             │            │ 'Submit' missing; DOM has  │ name: /Submit|Save/i }) or  │
│                            │                 │                             │            │ 'Save'                     │ add a stable data-testid.   │
├────────────────────────────┼─────────────────┼─────────────────────────────┼────────────┼────────────────────────────┼─────────────────────────────┤
│ clicks Checkout button     │ TEST_BROKEN     │ DOM element redundancy (Web │ high       │ strict mode violation:     │ Scope getByRole('button', { │
│ from header                │                 │ app complexity)             │            │ getByRole('button', {      │ name: 'Checkout' }) to the  │
│                            │                 │                             │            │ name: 'Checkout' })        │ intended container (e.g.    │
│                            │                 │                             │            │ resolved to 2 elements     │ header/region) or add a ... │
├────────────────────────────┼─────────────────┼─────────────────────────────┼────────────┼────────────────────────────┼─────────────────────────────┤
│ calculates cart total      │ APP_DEFECT      │ Wrong business result (App  │ high       │ Expected '$40.00' vs       │ File a bug: the element     │
│ accurately                 │                 │ defect)                     │            │ Received '$55.00' (element │ rendered but returned a     │
│                            │                 │                             │            │ found)                     │ wrong business value.       │
├────────────────────────────┼─────────────────┼─────────────────────────────┼────────────┼────────────────────────────┼─────────────────────────────┤
│ applies coupon code on     │ APP_DEFECT      │ Uncaught page error (App    │ high       │ pageerror: TypeError:      │ File a frontend bug for the │
│ cart page                  │                 │ defect)                     │            │ Cannot read properties of  │ uncaught JavaScript         │
│                            │                 │                             │            │ undefined (reading         │ exception.                  │
│                            │                 │                             │            │ 'toUpperCase')             │                             │
└────────────────────────────┴─────────────────┴─────────────────────────────┴────────────┴────────────────────────────┴─────────────────────────────┘
Summary (14 failures): APP_DEFECT: 3, EXTERNAL: 1, FRAMEWORK_LIMIT: 1, TEST_BROKEN: 9
```

## Evaluation results

`demo/ground_truth.csv` (v2) was committed before `pw_blame/rules.py` or `eval/run_eval.py` existed (`de4301c`).
`demo/ground_truth_v3.csv` was first scored with frozen rules (`f20e19e`), then re-scored after adding general HTTP 4xx and DNS failure detection (`b2ed3b6`, so `v3` is **no longer unseen**).
`demo/ground_truth_v4.csv` is the next truly unseen benchmark, scored with `rules.py`, `classify.py`, and `parse.py` untouched.
Full tables, confusion matrices, dropped rows, and miss explanations live in [eval/RESULTS.md](eval/RESULTS.md).

| Split / Run | Verdict accuracy | Primary aspect accuracy | Multi-label recall | Notes |
| --- | :---: | :---: | :---: | --- |
| In-sample (`demo v2`, pre-trace baseline) | 10/14 (71.4%) | 10/14 (71.4%) | 10/14 (71.4%) | 4 misses honestly marked `UNKNOWN` |
| In-sample (`demo v2`, post-trace) | 14/14 (100.0%) | 14/14 (100.0%) | 14/14 (100.0%) | Recovers HTTP 500, `pageError`, role/text rename, CSS class rename |
| Held-out unseen (`demo v3`, frozen rules at `f20e19e`) | 2/6 (33.3%) | 1/6 (16.7%) | 1/6 (16.7%) | 3 of 9 rows passed and dropped; exposed 4xx, DNS, date, hover, and overlay gaps |
| Post-fix re-score (`demo v3`, **no longer unseen**) | 4/6 (66.7%) | 3/6 (50.0%) | 3/6 (50.0%) | After general 4xx + DNS fixes (`b2ed3b6`); overlay, timezone, and hover rules NOT patched |
| **Held-out unseen (`demo v4`, truly unseen)** | **8/10 (80.0%)** | **8/10 (80.0%)** | **8/10 (80.0%)** | 2 misses honestly marked `UNKNOWN` (silent logic bug, closed Shadow DOM) |

`pw-blame` returns `UNKNOWN` whenever no signature matches instead of guessing.

## Limitations

- **Rule-based heuristics:** silent logic bugs, closed Shadow DOM, date bugs vs drift, and unexpected error wrappers can land in `UNKNOWN` or misclassify. See the frozen `demo v3` (`2/6`) and truly unseen `demo v4` (`8/10`) rows above alongside `14/14` in-sample.
- **Playwright only:** parses Playwright JSON reports, `trace.zip` archives, and `error-context.md` snapshots; Selenium and Cypress are not supported yet.
- **Small synthetic benchmarks:** 14 in-sample (`v2`), 6 failing (`v3`), and 10 failing unseen (`v4`) cases on a minimal "Todo + Checkout" app are a sanity check, not proof of generalization.
- **Not yet validated on industrial suites:** real production apps have noisier DOMs, flaky networks, third-party analytics, and domain-specific assertions.

## Next steps

- Package as a reusable GitHub Action that posts the Markdown triage table directly on pull requests.
- Build a larger benchmark from real open-source projects' failing Playwright suites (including compound multi-cause failures).
- Compare `pw-blame`'s labels against the paper's Mind2Web failure cases and measure LLM repair quality with and without `pw-blame` diagnostic context.

## License

MIT — see [LICENSE](LICENSE).
