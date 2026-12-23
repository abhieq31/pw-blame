# Evaluation Results

## In-sample results (`demo v2`)

- **Dataset:** `ground_truth.csv` (14 seeded failures against demo app v2)
- **Verdict accuracy:** 14/14 (100.0%)
- **Primary paper-aspect accuracy:** 14/14 (100.0%)
- **Multi-label aspect recall:** 14/14 (100.0%)
- **Run context:** Post-trace run (trace.zip + error-context.md enabled; improved from 10/14 [71.4%] pre-trace baseline)

> **Methodology note:** `demo/ground_truth.csv` was written before `pw_blame/rules.py` or this evaluator existed (commit `de4301c`). Rules use generic Playwright signatures, fuzzy matching, and trace events without demo-specific string constants.

### Per-Failure Results

| Test | Expected Verdict | Pred Verdict | V | Expected Aspect | Pred Aspect | A | Label Recall | Category | Confidence | Evidence |
| --- | --- | --- | :---: | --- | --- | :---: | :---: | --- | --- | --- |
| adds a todo using Submit button | TEST_BROKEN | TEST_BROKEN | ✓ | WEB_APP_COMPLEXITY | WEB_APP_COMPLEXITY | ✓ | ✓ | Incidental GUI update | high | Role 'button' name 'Submit' missing; DOM has 'Save' |
| clears completed todos via action class | TEST_BROKEN | TEST_BROKEN | ✓ | WEB_APP_COMPLEXITY | WEB_APP_COMPLEXITY | ✓ | ✓ | Incidental GUI update | high | Class '.clear-completed-btn' missing; DOM has '.clear-finished-btn' (token/sy... |
| toggles first todo using structural CSS path | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Element locator design | high | Fragile locator timed out: locator('main > section > ul > li:nth-child(1) > b... |
| clicks Checkout button from header | TEST_BROKEN | TEST_BROKEN | ✓ | WEB_APP_COMPLEXITY | WEB_APP_COMPLEXITY | ✓ | ✓ | DOM element redundancy | high | strict mode violation: getByRole('button', { name: 'Checkout' }) resolved to ... |
| displays upcoming billing deadline | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Test data specificity | high | Expected 'Plan renews on 2025-06-15 (2 days left)' vs Received 'Plan renews o... |
| completes express checkout workflow | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Alignment with application logic | high | Prerequisite/validation message received: 'Please accept the terms and condit... |
| selects shipping country and city | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Interaction readiness | high | element is not enabled (locator('#city-select')) |
| clicks export button below archive list | FRAMEWORK_LIMIT | FRAMEWORK_LIMIT | ✓ | AUTOMATION_FRAMEWORK | AUTOMATION_FRAMEWORK | ✓ | ✓ | Framework scrolling behavior | high | element is outside of the viewport (locator('#export-archive')) |
| saves notification preferences | EXTERNAL | EXTERNAL | ✓ | EXTERNAL_FACTORS | EXTERNAL_FACTORS | ✓ | ✓ | Application-native dynamic pop-ups | high | <div role="dialog" aria-modal="true" class="cookie-modal-overlay" aria-label=... |
| enters payment card number in billing iframe | TEST_BROKEN | TEST_BROKEN | ✓ | WEB_APP_COMPLEXITY | WEB_APP_COMPLEXITY | ✓ | ✓ | Complex iframe structure | high | locator('#payment-frame').contentFrame().locator('#card-number') (iframe dept... |
| opens Help center in new tab | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Cross-window/tab interaction | high | waiting for event "popup" |
| submits cart checkout to backend API | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Server 5xx error | high | HTTP 500 from POST http://127.0.0.1:3101/api/checkout |
| calculates cart total accurately | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Wrong business result | high | Expected '$40.00' vs Received '$55.00' (element found) |
| applies coupon code on cart page | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Uncaught page error | high | pageerror: TypeError: Cannot read properties of undefined (reading 'toUpperCa... |

### Verdict Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_BROKEN | APP_DEFECT | FRAMEWORK_LIMIT | EXTERNAL |
| --- | --- | --- | --- | --- |
| TEST_BROKEN | 9 | 0 | 0 | 0 |
| APP_DEFECT | 0 | 3 | 0 | 0 |
| FRAMEWORK_LIMIT | 0 | 0 | 1 | 0 |
| EXTERNAL | 0 | 0 | 0 | 1 |

### Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_SCRIPT_DESIGN | WEB_APP_COMPLEXITY | AUTOMATION_FRAMEWORK | EXTERNAL_FACTORS | APP_DEFECT |
| --- | --- | --- | --- | --- | --- |
| TEST_SCRIPT_DESIGN | 5 | 0 | 0 | 0 | 0 |
| WEB_APP_COMPLEXITY | 0 | 4 | 0 | 0 | 0 |
| AUTOMATION_FRAMEWORK | 0 | 0 | 1 | 0 | 0 |
| EXTERNAL_FACTORS | 0 | 0 | 0 | 1 | 0 |
| APP_DEFECT | 0 | 0 | 0 | 0 | 3 |

### Misses & Analysis (`demo v2`)

No misses on this 14-case synthetic benchmark. That does **not** mean `pw-blame` generalizes perfectly: real industrial suites contain compound failures, custom error wrappers, and domain-specific assertions not represented here.

---

## `demo v3` results (frozen unseen vs post-fix — NO LONGER UNSEEN)

- **Dataset:** `ground_truth_v3.csv` (9 authored rows against demo app v3; 3 passed and dropped; 6 failing rows scored)
- **Frozen rules (truly unseen, commit `f20e19e`):** 2/6 (33.3%) verdict accuracy, 1/6 (16.7%) primary aspect accuracy, 1/6 (16.7%) multi-label recall (3 of 9 rows passed and dropped)
- **After general 4xx + DNS fixes (commit `b2ed3b6`, NO LONGER UNSEEN):** 4/6 (66.7%) verdict accuracy, 3/6 (50.0%) primary aspect accuracy, 3/6 (50.0%) multi-label recall
- **Scope discipline:** only general HTTP 4xx and `net::ERR_NAME_NOT_RESOLVED` DNS handling were added; cookie overlay, timezone date, and hover-only menu rules were intentionally NOT patched.

### Dropped rows (passed on v3)

- **`adds a todo using Submit button`** (`Input placeholder text changed from v1 wording; test locates input by old placeholder`): dropped because the test locates `#todo-input` by ID, not by placeholder, so changing the placeholder passed.
- **`applies coupon code on cart page`** (`Success message shows but discount is not applied to the total`): dropped because the test only asserts `#coupon-status` equals `'Coupon applied'` and never checks `#cart-total`.
- **`saves notification preferences`** (`Checkbox label text renamed; test uses old label`): dropped because the test clicks `#save-settings` directly and never interacts with the renamed checkbox label.

### Per-Failure Results

| Test | Expected Verdict | Pred Verdict | V | Expected Aspect | Pred Aspect | A | Label Recall | Category | Confidence | Evidence |
| --- | --- | --- | :---: | --- | --- | :---: | :---: | --- | --- | --- |
| clicks Checkout button from header | TEST_BROKEN | EXTERNAL | ✗ | WEB_APP_COMPLEXITY | EXTERNAL_FACTORS | ✗ | ✗ | Application-native dynamic pop-ups | high | <div role="dialog" aria-label="Cookie consent" class="cookie-consent-overlay"... |
| displays upcoming billing deadline | APP_DEFECT | TEST_BROKEN | ✗ | APP_DEFECT | TEST_SCRIPT_DESIGN | ✗ | ✗ | Test data specificity | high | Expected 'Plan renews on 2025-06-15 (2 days left)' vs Received 'Plan renews o... |
| calculates cart total accurately | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Wrong business result | high | Expected '$40.00' vs Received '$48.40' (element found) |
| submits cart checkout to backend API | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | HTTP 4xx error | high | HTTP 422 from POST http://127.0.0.1:3102/api/checkout |
| clicks export button below archive list | TEST_BROKEN | TEST_BROKEN | ✓ | WEB_APP_COMPLEXITY | TEST_SCRIPT_DESIGN | ✗ | ✗ | Interaction readiness | high | element is not visible (locator('#export-archive')) |
| opens Help center in new tab | EXTERNAL | EXTERNAL | ✓ | EXTERNAL_FACTORS | EXTERNAL_FACTORS | ✓ | ✓ | External host unreachable (DNS) | high | net::ERR_NAME_NOT_RESOLVED for GET https://help.nonexistent-pw-blame-domain.i... |

### Verdict Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_BROKEN | APP_DEFECT | EXTERNAL |
| --- | --- | --- | --- |
| TEST_BROKEN | 1 | 0 | 1 |
| APP_DEFECT | 1 | 2 | 0 |
| EXTERNAL | 0 | 0 | 1 |

### Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_SCRIPT_DESIGN | WEB_APP_COMPLEXITY | EXTERNAL_FACTORS | APP_DEFECT |
| --- | --- | --- | --- | --- |
| TEST_SCRIPT_DESIGN | 0 | 0 | 0 | 0 |
| WEB_APP_COMPLEXITY | 1 | 0 | 1 | 0 |
| EXTERNAL_FACTORS | 0 | 0 | 1 | 0 |
| APP_DEFECT | 1 | 0 | 0 | 2 |

### Remaining Misses & Analysis (`demo v3`, post-fix)

- **`clicks Checkout button from header`**: expected `TEST_BROKEN` / `WEB_APP_COMPLEXITY`, got `EXTERNAL` / `EXTERNAL_FACTORS`. Evidence seen: `<div role="dialog" aria-label="Cookie consent" class="cookie-consent-overlay">…</div> intercepts pointer events`. Taxonomy/rule disagreement (intentionally NOT patched): `rule_pointer_intercepted` maps `dialog`/`cookie`/`overlay` to `EXTERNAL` / `EXTERNAL_FACTORS` (`Application-native dynamic pop-ups`, matching ASE 2025 Table II), whereas `ground_truth_v3.csv` labeled it `TEST_BROKEN` / `WEB_APP_COMPLEXITY`.
- **`displays upcoming billing deadline`**: expected `APP_DEFECT` / `APP_DEFECT`, got `TEST_BROKEN` / `TEST_SCRIPT_DESIGN`. Evidence seen: `Expected 'Plan renews on 2025-06-15 (2 days left)' vs Received 'Plan renews on 2025-06-14 (2 days left)' (token: 2025...`. Heuristics confuse a date bug with stale test data (intentionally NOT patched): `rule_test_data_specificity` fires whenever `Expected` contains a date token (`2025-06-15`), and `rule_business_assertion_defect` skips assertions containing dates. Without clock/app context, rules cannot tell a 1-day timezone formatting bug apart from a drifted hardcoded date.
- **`clicks export button below archive list`**: expected `TEST_BROKEN` / `WEB_APP_COMPLEXITY`, got `TEST_BROKEN` / `TEST_SCRIPT_DESIGN`. Evidence seen: `element is not visible (locator('#export-archive'))`. Verdict matched (`TEST_BROKEN`), aspect missed (intentionally NOT patched): CSS `display: none` inside a hover-only menu surfaces as `element is not visible`, triggering `rule_interaction_readiness` (`TEST_SCRIPT_DESIGN`). Rules do not inspect CSS `:hover` rules or menu structure.

---

## Held-out (unseen) results (`demo v4`)

- **Dataset:** `ground_truth_v4.csv` (10 authored rows against demo app v4; 0 passed and dropped; 10 failing rows scored)
- **Verdict accuracy:** 8/10 (80.0%)
- **Primary paper-aspect accuracy:** 8/10 (80.0%)
- **Multi-label aspect recall:** 8/10 (80.0%)
- **Frozen analyzer:** `demo/ground_truth_v4.csv` and `--version=v4` were written after commit `b2ed3b6` with `pw_blame/rules.py`, `pw_blame/classify.py`, `pw_blame/parse.py`, and `demo/tests/todo-checkout.spec.ts` completely untouched.

### Dropped rows (passed on v4)

None — all 10 ground truth rows failed on v4.

### Per-Failure Results

| Test | Expected Verdict | Pred Verdict | V | Expected Aspect | Pred Aspect | A | Label Recall | Category | Confidence | Evidence |
| --- | --- | --- | :---: | --- | --- | :---: | :---: | --- | --- | --- |
| adds a todo using Submit button | APP_DEFECT | UNKNOWN | ✗ | APP_DEFECT | UNKNOWN | ✗ | ✗ | Unclassified failure | low | Error: expect(locator).toHaveText(expected) failed |
| clears completed todos via action class | TEST_BROKEN | UNKNOWN | ✗ | WEB_APP_COMPLEXITY | UNKNOWN | ✗ | ✗ | Unclassified failure | low | Error: locator.click: Test timeout of 5000ms exceeded. |
| toggles first todo using structural CSS path | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Element locator design | high | Fragile locator timed out: locator('main > section > ul > li:nth-child(1) > b... |
| clicks Checkout button from header | TEST_BROKEN | TEST_BROKEN | ✓ | TEST_SCRIPT_DESIGN | TEST_SCRIPT_DESIGN | ✓ | ✓ | Alignment with application logic | medium | Expected '/\/cart$/' vs Received 'http://127.0.0.1:3103/checkout?mode=express' |
| completes express checkout workflow | EXTERNAL | EXTERNAL | ✓ | EXTERNAL_FACTORS | EXTERNAL_FACTORS | ✓ | ✓ | Third-party content | high | <div class="third-party chat-widget-overlay">Live Chat Widget</div> intercept... |
| selects shipping country and city | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Uncaught page error | high | pageerror: ReferenceError: loadRegionalCities is not defined |
| saves notification preferences | FRAMEWORK_LIMIT | FRAMEWORK_LIMIT | ✓ | AUTOMATION_FRAMEWORK | AUTOMATION_FRAMEWORK | ✓ | ✓ | Framework wait behavior | high | <div class="loading-curtain">Loading preferences...</div> intercepts pointer ... |
| submits cart checkout to backend API | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Server 5xx error | high | HTTP 503 from POST http://127.0.0.1:3103/api/checkout |
| calculates cart total accurately | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | Wrong business result | high | Expected '$40.00' vs Received '$4000' (element found) |
| applies coupon code on cart page | APP_DEFECT | APP_DEFECT | ✓ | APP_DEFECT | APP_DEFECT | ✓ | ✓ | HTTP 4xx error | high | HTTP 409 from POST http://127.0.0.1:3103/api/coupon |

### Verdict Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_BROKEN | APP_DEFECT | FRAMEWORK_LIMIT | EXTERNAL | UNKNOWN |
| --- | --- | --- | --- | --- | --- |
| TEST_BROKEN | 2 | 0 | 0 | 0 | 1 |
| APP_DEFECT | 0 | 4 | 0 | 0 | 1 |
| FRAMEWORK_LIMIT | 0 | 0 | 1 | 0 | 0 |
| EXTERNAL | 0 | 0 | 0 | 1 | 0 |
| UNKNOWN | 0 | 0 | 0 | 0 | 0 |

### Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_SCRIPT_DESIGN | WEB_APP_COMPLEXITY | AUTOMATION_FRAMEWORK | EXTERNAL_FACTORS | APP_DEFECT | UNKNOWN |
| --- | --- | --- | --- | --- | --- | --- |
| TEST_SCRIPT_DESIGN | 2 | 0 | 0 | 0 | 0 | 0 |
| WEB_APP_COMPLEXITY | 0 | 0 | 0 | 0 | 0 | 1 |
| AUTOMATION_FRAMEWORK | 0 | 0 | 1 | 0 | 0 | 0 |
| EXTERNAL_FACTORS | 0 | 0 | 0 | 1 | 0 | 0 |
| APP_DEFECT | 0 | 0 | 0 | 0 | 4 | 1 |
| UNKNOWN | 0 | 0 | 0 | 0 | 0 | 0 |

### Misses & Analysis (Held-out v4)

- **`adds a todo using Submit button`**: expected `APP_DEFECT` / `APP_DEFECT`, got `UNKNOWN` / `UNKNOWN`. Evidence seen: `Error: expect(locator).toHaveText(expected) failed`. Silent logic bug produces no diagnostic signal: the inverted length check (`text.length < 100`) drops the submission without throwing a JS error or failing any network request, leaving `#todo-status` empty. `Expected: "Added: Buy milk"` vs `Received: ""` matches no rule, so `pw-blame` honestly returns `UNKNOWN`.
- **`clears completed todos via action class`**: expected `TEST_BROKEN` / `WEB_APP_COMPLEXITY`, got `UNKNOWN` / `UNKNOWN`. Evidence seen: `Error: locator.click: Test timeout of 5000ms exceeded.`. Closed Shadow DOM hides the button from Playwright and trace snapshots: `attachShadow({ mode: 'closed' })` prevents the error message and snapshot from exposing any shadow-root cue, so the timeout reads as a generic missing locator and `pw-blame` honestly returns `UNKNOWN`.
