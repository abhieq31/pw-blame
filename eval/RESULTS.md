# Evaluation Results

## Summary

- **Dataset:** `ground_truth.csv` (14 seeded failures against demo app v2)
- **Verdict accuracy:** 14/14 (100.0%)
- **Primary paper-aspect accuracy:** 14/14 (100.0%)
- **Multi-label aspect recall:** 14/14 (100.0%)
- **Run context:** Post-trace run (trace.zip + error-context.md enabled; improved from 10/14 [71.4%] pre-trace baseline)

> **Methodology note:** `demo/ground_truth.csv` was written before `pw_blame/rules.py` or this evaluator existed (commit `de4301c`). Rules use generic Playwright signatures, fuzzy matching, and trace events without demo-specific string constants.

## Per-Failure Results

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

## Verdict Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_BROKEN | APP_DEFECT | FRAMEWORK_LIMIT | EXTERNAL |
| --- | --- | --- | --- | --- |
| TEST_BROKEN | 9 | 0 | 0 | 0 |
| APP_DEFECT | 0 | 3 | 0 | 0 |
| FRAMEWORK_LIMIT | 0 | 0 | 1 | 0 |
| EXTERNAL | 0 | 0 | 0 | 1 |

## Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_SCRIPT_DESIGN | WEB_APP_COMPLEXITY | AUTOMATION_FRAMEWORK | EXTERNAL_FACTORS | APP_DEFECT |
| --- | --- | --- | --- | --- | --- |
| TEST_SCRIPT_DESIGN | 5 | 0 | 0 | 0 | 0 |
| WEB_APP_COMPLEXITY | 0 | 4 | 0 | 0 | 0 |
| AUTOMATION_FRAMEWORK | 0 | 0 | 1 | 0 | 0 |
| EXTERNAL_FACTORS | 0 | 0 | 0 | 1 | 0 |
| APP_DEFECT | 0 | 0 | 0 | 0 | 3 |

## Misses & Analysis

No misses on this 14-case synthetic benchmark. That does **not** mean `pw-blame` generalizes perfectly: real industrial suites contain compound failures, custom error wrappers, and domain-specific assertions not represented here.

---

## Held-out (unseen) results

- **Dataset:** `ground_truth_v3.csv` (9 authored rows against demo app v3; 3 passed and dropped; 6 failing rows scored)
- **Verdict accuracy:** 2/6 (33.3%)
- **Primary paper-aspect accuracy:** 1/6 (16.7%)
- **Multi-label aspect recall:** 1/6 (16.7%)
- **Frozen analyzer:** `pw_blame/rules.py`, `pw_blame/classify.py`, and `pw_blame/parse.py` were NOT edited for v3. Neither the app changes nor the v1 tests were tweaked to force failures or improve scores.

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
| submits cart checkout to backend API | APP_DEFECT | UNKNOWN | ✗ | APP_DEFECT | UNKNOWN | ✗ | ✗ | Unclassified failure | low | Error: expect(locator).toContainText(expected) failed |
| clicks export button below archive list | TEST_BROKEN | TEST_BROKEN | ✓ | WEB_APP_COMPLEXITY | TEST_SCRIPT_DESIGN | ✗ | ✗ | Interaction readiness | high | element is not visible (locator('#export-archive')) |
| opens Help center in new tab | EXTERNAL | UNKNOWN | ✗ | EXTERNAL_FACTORS | UNKNOWN | ✗ | ✗ | Unclassified failure | low | Error: expect(locator).toBeVisible() failed |

### Verdict Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_BROKEN | APP_DEFECT | EXTERNAL | UNKNOWN |
| --- | --- | --- | --- | --- |
| TEST_BROKEN | 1 | 0 | 1 | 0 |
| APP_DEFECT | 1 | 1 | 0 | 1 |
| EXTERNAL | 0 | 0 | 0 | 1 |
| UNKNOWN | 0 | 0 | 0 | 0 |

### Paper-Aspect Confusion Matrix (rows = expected, cols = predicted)

| Expected \ Predicted | TEST_SCRIPT_DESIGN | WEB_APP_COMPLEXITY | EXTERNAL_FACTORS | APP_DEFECT | UNKNOWN |
| --- | --- | --- | --- | --- | --- |
| TEST_SCRIPT_DESIGN | 0 | 0 | 0 | 0 | 0 |
| WEB_APP_COMPLEXITY | 1 | 0 | 1 | 0 | 0 |
| EXTERNAL_FACTORS | 0 | 0 | 0 | 0 | 1 |
| APP_DEFECT | 1 | 0 | 0 | 1 | 1 |
| UNKNOWN | 0 | 0 | 0 | 0 | 0 |

### Misses & Analysis (Held-out v3)

- **`clicks Checkout button from header`**: expected `TEST_BROKEN` / `WEB_APP_COMPLEXITY`, got `EXTERNAL` / `EXTERNAL_FACTORS`. Evidence seen: `<div role="dialog" aria-label="Cookie consent" class="cookie-consent-overlay">…</div> intercepts pointer events`. Taxonomy/rule disagreement: `rule_pointer_intercepted` matches `dialog`/`cookie`/`overlay` and maps it to `EXTERNAL` / `EXTERNAL_FACTORS` (`Application-native dynamic pop-ups`, matching ASE 2025 Table II), whereas `ground_truth_v3.csv` labeled it `TEST_BROKEN` / `WEB_APP_COMPLEXITY`.
- **`displays upcoming billing deadline`**: expected `APP_DEFECT` / `APP_DEFECT`, got `TEST_BROKEN` / `TEST_SCRIPT_DESIGN`. Evidence seen: `Expected 'Plan renews on 2025-06-15 (2 days left)' vs Received 'Plan renews on 2025-06-14 (2 days left)' (token: 2025...`. Heuristics confuse a date bug with stale test data: `rule_test_data_specificity` fires whenever `Expected` contains a date token (`2025-06-15`), and `rule_business_assertion_defect` explicitly skips assertions containing dates. Without app-side or clock context, the rules cannot tell a 1-day timezone formatting bug apart from a drifted hardcoded date.
- **`submits cart checkout to backend API`**: expected `APP_DEFECT` / `APP_DEFECT`, got `UNKNOWN` / `UNKNOWN`. Evidence seen: `Error: expect(locator).toContainText(expected) failed`. HTTP 4xx responses are not extracted: trace `.network` recorded `POST /api/checkout` returning `422 Unprocessable Entity`, but `parse.py` only collects `status >= 500` and `rule_server_5xx` only checks 5xx. The remaining assertion (`Expected substring: "placed"` vs `Received string: "Checkout failed"`) matched no rule, so `pw-blame` returned `UNKNOWN`.
- **`clicks export button below archive list`**: expected `TEST_BROKEN` / `WEB_APP_COMPLEXITY`, got `TEST_BROKEN` / `TEST_SCRIPT_DESIGN`. Evidence seen: `element is not visible (locator('#export-archive'))`. Verdict matched (`TEST_BROKEN`), aspect missed: hiding `#export-archive` with CSS `display: none` inside a hover-only menu surfaces as Playwright's `element is not visible`, which triggers `rule_interaction_readiness` (`TEST_SCRIPT_DESIGN`). Rules do not inspect CSS `:hover` rules or menu structure.
- **`opens Help center in new tab`**: expected `EXTERNAL` / `EXTERNAL_FACTORS`, got `UNKNOWN` / `UNKNOWN`. Evidence seen: `Error: expect(locator).toBeVisible() failed`. No DNS/network-failure rule exists: the popup tab opened (so `waitForEvent('popup')` succeeded and `rule_cross_window_tab` did not fire), then `expect(heading).toBeVisible()` failed with `element(s) not found`. Trace `.network` recorded `status=-1` (`net::ERR_NAME_NOT_RESOLVED`) for the external `.invalid` host, which `parse.py` ignores because it only extracts HTTP `status >= 500`.
