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
