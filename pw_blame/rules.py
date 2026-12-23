"""Deterministic signature rules mapped to ASE 2025 taxonomy + APP_DEFECT."""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from pw_blame.parse import Failure


class Aspect(StrEnum):
    """Primary blame aspects from Zhang et al. (ASE 2025 Table II), plus APP_DEFECT."""

    AUTOMATION_FRAMEWORK = "AUTOMATION_FRAMEWORK"
    TEST_SCRIPT_DESIGN = "TEST_SCRIPT_DESIGN"
    WEB_APP_COMPLEXITY = "WEB_APP_COMPLEXITY"
    EXTERNAL_FACTORS = "EXTERNAL_FACTORS"
    APP_DEFECT = "APP_DEFECT"
    UNKNOWN = "UNKNOWN"

    @property
    def display_name(self) -> str:
        return {
            Aspect.AUTOMATION_FRAMEWORK: "Automation framework",
            Aspect.TEST_SCRIPT_DESIGN: "Test script design",
            Aspect.WEB_APP_COMPLEXITY: "Web app complexity",
            Aspect.EXTERNAL_FACTORS: "External factors",
            Aspect.APP_DEFECT: "App defect",
            Aspect.UNKNOWN: "Unknown",
        }[self]


@dataclass(frozen=True, slots=True)
class Label:
    """A single diagnostic rule hit with taxonomy category, evidence, and fix suggestion."""

    rule_name: str
    aspect: Aspect
    category: str
    evidence: str
    suggested_fix: str
    weight: float = 1.0
    signals: int = 1


RuleFn = Callable[[Failure], list[Label]]

_HTTP_5XX_RE = re.compile(
    r"\b(?:HTTP(?:/\d(?:\.\d)?)?\s+|status(?:\s+code)?[:=\s]+)(5\d{2})\b",
    re.IGNORECASE,
)
_HTTP_4XX_RE = re.compile(
    r"\b(?:HTTP(?:/\d(?:\.\d)?)?\s+|status(?:\s+code)?[:=\s]+)(4\d{2})\b",
    re.IGNORECASE,
)
_DNS_ERROR_RE = re.compile(r"(?:net::)?ERR_NAME_NOT_RESOLVED", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[^\s'\"<>]+|/[a-zA-Z0-9._/-]*api/[a-zA-Z0-9._/-]+")
_PAGE_ERROR_RE = re.compile(
    r"\b(?:pageerror|uncaught\s+(?:typeerror|referenceerror|rangeerror|syntaxerror|error))\b"
    r"[^\n]*",
    re.IGNORECASE,
)
_STRICT_MODE_RE = re.compile(
    r"strict mode violation:\s*(.+?)\s+resolved to\s+(\d+)\s+elements?",
    re.IGNORECASE,
)
_INTERCEPT_RE = re.compile(r"([^\n]+?)\s+intercepts pointer events", re.IGNORECASE)
_THIRD_PARTY_RE = re.compile(
    r"\b(?:ad-|ads|advert|third-party|doubleclick|chat-widget|intercom|sponsor|analytics)\b",
    re.IGNORECASE,
)
_OVERLAY_RE = re.compile(
    r"\b(?:modal|dialog|popup|pop-up|cookie|consent|banner|promo|overlay|backdrop|toast|"
    r"newsletter)\b",
    re.IGNORECASE,
)
_VIEWPORT_RE = re.compile(
    r"(?:element is outside of the viewport|outside of the viewport|not in viewport|"
    r"toBeInViewport)",
    re.IGNORECASE,
)
_READINESS_RE = re.compile(
    r"(element is not enabled|element is disabled|element is not visible|"
    r"element is not editable|did not find some options|element is not stable)",
    re.IGNORECASE,
)
_CROSS_TAB_RE = re.compile(
    r'(Target page, context or browser has been closed|'
    r'waiting for event "(?:popup|page)"|'
    r"waitForEvent\(['\"](?:popup|page)['\"]\))",
    re.IGNORECASE,
)
_EXPECTED_RE = re.compile(r"Expected(?:\s+(?:substring|pattern|value))?:\s*(.+)")
_RECEIVED_RE = re.compile(r"Received(?:\s+(?:string|value))?:\s*(.+)")
_DATE_OR_REL_TIME_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?|"
    r"\d+\s+(?:second|minute|hour|day|week|month|year)s?\s+(?:left|ago|remaining)|"
    r"today|tomorrow|yesterday|"
    r"\d{2}:\d{2}(?::\d{2})?)\b",
    re.IGNORECASE,
)
_WORKFLOW_GATE_RE = re.compile(
    r"\b(?:required|please accept|must accept|agree to|accept the terms|terms and conditions|"
    r"step\s+\d+|consent|complete\s+.+?\s+first|validation)\b",
    re.IGNORECASE,
)
_BUSINESS_NUM_RE = re.compile(r"(?:[$€£¥]\s*\d+(?:[.,]\d+)?|\b\d+(?:[.,]\d+)?%|\b\d+(?:\.\d+)?\b)")
_SHADOW_DOM_RE = re.compile(
    r"\b(?:shadow[\s-]?root|shadow[\s-]?dom|closed shadow)\b", re.IGNORECASE
)
_IFRAME_RE = re.compile(r"(?:frameLocator\(|contentFrame\(\)|<iframe\b|\biframe\b)", re.IGNORECASE)
_FRAGILE_LOCATOR_RE = re.compile(
    r"(?::nth-child\(|:nth-of-type\(|:first-child\b|:last-child\b|"
    r"/html/|\[[0-9]+\])",
    re.IGNORECASE,
)
_ROLE_LOCATOR_RE = re.compile(
    r"getByRole\(\s*['\"]([^'\"]+)['\"]\s*,\s*\{[^}]*name\s*:\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
_TEXT_LOCATOR_RE = re.compile(r"getBy(?:Text|Label|Placeholder)\(\s*['\"]([^'\"]+)['\"]")
_CLASS_LOCATOR_RE = re.compile(r"locator\(\s*['\"]\.([a-zA-Z0-9_-]+)['\"]\s*\)")
_ID_LOCATOR_RE = re.compile(r"locator\(\s*['\"]#([a-zA-Z0-9_-]+)['\"]\s*\)")

# General UI action/state synonym groups used to spot incidental text updates.
_UI_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"submit", "save", "apply", "send"}),
    frozenset({"add", "create", "new"}),
    frozenset({"delete", "remove", "discard"}),
    frozenset({"clear", "clean", "reset", "empty"}),
    frozenset({"done", "completed", "finished"}),
    frozenset({"sign in", "log in", "login", "signin"}),
    frozenset({"sign out", "log out", "logout", "signout"}),
    frozenset({"confirm", "continue", "proceed"}),
    frozenset({"close", "dismiss", "cancel"}),
    frozenset({"edit", "update", "modify"}),
    frozenset({"search", "find", "lookup"}),
    frozenset({"buy", "purchase", "order"}),
)


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _extract_expected_received(error_message: str) -> tuple[str | None, str | None]:
    exp_match = _EXPECTED_RE.search(error_message)
    rec_match = _RECEIVED_RE.search(error_message)
    expected = _strip_quotes(exp_match.group(1)) if exp_match else None
    received = _strip_quotes(rec_match.group(1)) if rec_match else None
    return expected, received


def _is_synonym_pair(left: str, right: str) -> bool:
    a = left.strip().lower()
    b = right.strip().lower()
    if not a or not b or a == b:
        return False
    return any(a in group and b in group for group in _UI_SYNONYM_GROUPS)


def _is_fuzzy_match(target: str, candidate: str, threshold: float = 0.65) -> bool:
    a = target.strip().lower()
    b = candidate.strip().lower()
    if not a or not b or a == b:
        return False
    if _is_synonym_pair(a, b):
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= threshold


def _is_fragile_locator(locator: str | None) -> bool:
    if not locator:
        return False
    if _FRAGILE_LOCATOR_RE.search(locator):
        return True
    return locator.count(">") >= 2


def rule_server_5xx(failure: Failure) -> list[Label]:
    """Detect HTTP 5xx server failures from trace network logs or error text."""
    if failure.trace_data.network_5xx:
        err = failure.trace_data.network_5xx[0]
        method = f"{err.method} " if err.method else ""
        return [
            Label(
                rule_name="server_5xx",
                aspect=Aspect.APP_DEFECT,
                category="Server 5xx error",
                evidence=f"HTTP {err.status} from {method}{err.url}",
                suggested_fix="File a backend bug and inspect server logs for this 5xx response.",
                weight=1.3,
                signals=2,
            )
        ]

    haystack = "\n".join([failure.error_message, failure.stderr, failure.stdout])
    match = _HTTP_5XX_RE.search(haystack)
    if match:
        status = match.group(1)
        url_match = _URL_RE.search(haystack)
        url_note = f" ({url_match.group(0)})" if url_match else ""
        return [
            Label(
                rule_name="server_5xx",
                aspect=Aspect.APP_DEFECT,
                category="Server 5xx error",
                evidence=f"HTTP {status}{url_note}",
                suggested_fix="File a backend bug and inspect server logs for this 5xx response.",
                weight=1.3,
                signals=2 if url_match else 1,
            )
        ]
    return []


def rule_http_4xx(failure: Failure) -> list[Label]:
    """Detect non-benign HTTP 4xx responses from trace network logs or error text."""
    if failure.trace_data.network_4xx:
        err = failure.trace_data.network_4xx[0]
        method = f"{err.method} " if err.method else ""
        return [
            Label(
                rule_name="http_4xx",
                aspect=Aspect.APP_DEFECT,
                category="HTTP 4xx error",
                evidence=f"HTTP {err.status} from {method}{err.url}",
                suggested_fix=(
                    "Inspect the failing 4xx API request/payload and file a bug if the app "
                    "sends invalid requests or rejects valid input."
                ),
                weight=1.1,
                signals=2,
            )
        ]

    haystack = "\n".join([failure.error_message, failure.stderr, failure.stdout])
    match = _HTTP_4XX_RE.search(haystack)
    if match:
        status = match.group(1)
        url_match = _URL_RE.search(haystack)
        url_note = f" ({url_match.group(0)})" if url_match else ""
        return [
            Label(
                rule_name="http_4xx",
                aspect=Aspect.APP_DEFECT,
                category="HTTP 4xx error",
                evidence=f"HTTP {status}{url_note}",
                suggested_fix=(
                    "Inspect the failing 4xx API request/payload and file a bug if the app "
                    "sends invalid requests or rejects valid input."
                ),
                weight=1.1,
                signals=2 if url_match else 1,
            )
        ]
    return []


def rule_external_dns_failure(failure: Failure) -> list[Label]:
    """Detect DNS resolution failures (net::ERR_NAME_NOT_RESOLVED) as external factors."""
    for nf in failure.trace_data.network_failures:
        if _DNS_ERROR_RE.search(nf.failure_text):
            method = f"{nf.method} " if nf.method else ""
            return [
                Label(
                    rule_name="external_dns_failure",
                    aspect=Aspect.EXTERNAL_FACTORS,
                    category="External host unreachable (DNS)",
                    evidence=f"{nf.failure_text} for {method}{nf.url}",
                    suggested_fix=(
                        "Verify external host/DNS availability or stub external domains "
                        "in test network routing."
                    ),
                    weight=1.1,
                    signals=2,
                )
            ]

    haystack = "\n".join([failure.error_message, failure.stderr])
    match = _DNS_ERROR_RE.search(haystack)
    if match:
        return [
            Label(
                rule_name="external_dns_failure",
                aspect=Aspect.EXTERNAL_FACTORS,
                category="External host unreachable (DNS)",
                evidence=match.group(0),
                suggested_fix=(
                    "Verify external host/DNS availability or stub external domains "
                    "in test network routing."
                ),
                weight=1.1,
                signals=1,
            )
        ]
    return []


def rule_uncaught_page_error(failure: Failure) -> list[Label]:
    """Detect uncaught runtime JavaScript errors from trace pageError events or logs."""
    if failure.trace_data.page_errors:
        err = failure.trace_data.page_errors[0]
        prefix = f"{err.name}: " if err.name and not err.message.startswith(err.name) else ""
        evidence = f"pageerror: {prefix}{err.message}".strip()
        return [
            Label(
                rule_name="uncaught_page_error",
                aspect=Aspect.APP_DEFECT,
                category="Uncaught page error",
                evidence=evidence[:160],
                suggested_fix="File a frontend bug for the uncaught JavaScript exception.",
                weight=1.3,
                signals=2,
            )
        ]

    haystack = "\n".join([failure.error_message, failure.error_stack, failure.stderr])
    match = _PAGE_ERROR_RE.search(haystack)
    if match:
        return [
            Label(
                rule_name="uncaught_page_error",
                aspect=Aspect.APP_DEFECT,
                category="Uncaught page error",
                evidence=match.group(0).strip()[:160],
                suggested_fix="File a frontend bug for the uncaught JavaScript exception.",
                weight=1.2,
                signals=1,
            )
        ]
    return []


def rule_strict_mode_violation(failure: Failure) -> list[Label]:
    """Detect Playwright strict mode violations caused by duplicate matching elements."""
    match = _STRICT_MODE_RE.search(failure.error_message)
    if not match:
        return []
    locator_expr, count = match.group(1).strip(), match.group(2)
    evidence = f"strict mode violation: {locator_expr} resolved to {count} elements"
    return [
        Label(
            rule_name="strict_mode_dom_redundancy",
            aspect=Aspect.WEB_APP_COMPLEXITY,
            category="DOM element redundancy",
            evidence=evidence,
            suggested_fix=(
                f"Scope {locator_expr} to the intended container (e.g. header/region) "
                "or add a unique data-testid."
            ),
            weight=1.0,
            signals=2,
        ),
        Label(
            rule_name="strict_mode_locator_design",
            aspect=Aspect.TEST_SCRIPT_DESIGN,
            category="Element locator design",
            evidence=f"Ambiguous locator matched {count} elements: {locator_expr}",
            suggested_fix=(
                "Tighten the locator with a parent landmark role or unique accessible name."
            ),
            weight=0.8,
            signals=1,
        ),
    ]


def rule_iframe_complexity(failure: Failure) -> list[Label]:
    """Detect failures involving iframe/frameLocator context or nested frames."""
    locator = failure.locator or ""
    step = failure.failed_step or ""
    target_text = "\n".join([locator, step])
    msg_frame_call = re.search(r"(?:frameLocator\(|contentFrame\(\))", failure.error_message)
    if _IFRAME_RE.search(target_text) or msg_frame_call:
        combined = f"{target_text}\n{failure.error_message}"
        confirmed_nested = (
            failure.trace_data.nested_iframe_depth >= 2
            or "contentFrame()" in combined
            or "frameLocator(" in combined
        )
        depth_note = (
            f" (iframe depth {failure.trace_data.nested_iframe_depth})"
            if failure.trace_data.nested_iframe_depth >= 2
            else ""
        )
        evidence = f"{locator or step or 'iframe locator'}{depth_note}"
        return [
            Label(
                rule_name="iframe_complexity",
                aspect=Aspect.WEB_APP_COMPLEXITY,
                category="Complex iframe structure",
                evidence=evidence[:160],
                suggested_fix=(
                    "Chain frameLocator() calls for each nested iframe level "
                    "and verify frame selectors in trace."
                ),
                weight=1.0,
                signals=2 if confirmed_nested else 1,
            )
        ]

    # Non-frame locator whose target id/class actually lives inside a child iframe snapshot.
    if failure.trace_data.has_iframe and locator:
        id_match = _ID_LOCATOR_RE.search(locator)
        if id_match and id_match.group(1) in failure.trace_data.iframe_ids:
            return [
                Label(
                    rule_name="iframe_complexity",
                    aspect=Aspect.WEB_APP_COMPLEXITY,
                    category="Complex iframe structure",
                    evidence=f"#{id_match.group(1)} found inside child iframe snapshot",
                    suggested_fix="Target the element through page.frameLocator(...) first.",
                    weight=1.0,
                    signals=2,
                )
            ]
        cls_match = _CLASS_LOCATOR_RE.search(locator)
        if cls_match and cls_match.group(1) in failure.trace_data.iframe_classes:
            return [
                Label(
                    rule_name="iframe_complexity",
                    aspect=Aspect.WEB_APP_COMPLEXITY,
                    category="Complex iframe structure",
                    evidence=f".{cls_match.group(1)} found inside child iframe snapshot",
                    suggested_fix="Target the element through page.frameLocator(...) first.",
                    weight=1.0,
                    signals=2,
                )
            ]
    return []


def rule_shadow_dom(failure: Failure) -> list[Label]:
    """Detect failures caused by shadow DOM encapsulation."""
    combined = "\n".join([failure.error_message, failure.locator or ""])
    match = _SHADOW_DOM_RE.search(combined)
    if not match:
        return []
    return [
        Label(
            rule_name="shadow_dom",
            aspect=Aspect.WEB_APP_COMPLEXITY,
            category="Deep shadow DOM structure",
            evidence=match.group(0),
            suggested_fix=(
                "Use Playwright CSS/role locators that pierce open shadow roots "
                "instead of XPath."
            ),
            weight=1.0,
            signals=1,
        )
    ]


def rule_pointer_intercepted(failure: Failure) -> list[Label]:
    """Detect clicks blocked by overlays, pop-ups, third-party widgets, or transient UI."""
    match = _INTERCEPT_RE.search(failure.error_message)
    if not match:
        return []
    interceptor = match.group(1).strip().lstrip("- ").strip()
    evidence = f"{interceptor} intercepts pointer events"

    if _THIRD_PARTY_RE.search(interceptor):
        return [
            Label(
                rule_name="pointer_intercepted_third_party",
                aspect=Aspect.EXTERNAL_FACTORS,
                category="Third-party content",
                evidence=evidence[:160],
                suggested_fix=(
                    "Block or mock third-party scripts/widgets in test setup, "
                    "or dismiss them before clicking."
                ),
                weight=1.1,
                signals=2,
            )
        ]

    if _OVERLAY_RE.search(interceptor):
        return [
            Label(
                rule_name="pointer_intercepted_popup",
                aspect=Aspect.EXTERNAL_FACTORS,
                category="Application-native dynamic pop-ups",
                evidence=evidence[:160],
                suggested_fix=(
                    "Dismiss the modal/banner before acting (e.g. via page.addLocatorHandler())."
                ),
                weight=1.1,
                signals=2,
            )
        ]

    return [
        Label(
            rule_name="pointer_intercepted_wait",
            aspect=Aspect.AUTOMATION_FRAMEWORK,
            category="Framework wait behavior",
            evidence=evidence[:160],
            suggested_fix=(
                "Wait for covering animations/transitions to finish before clicking "
                "the target element."
            ),
            weight=1.0,
            signals=2,
        )
    ]


def rule_scrolling_viewport(failure: Failure) -> list[Label]:
    """Detect elements remaining outside the viewport despite framework auto-scrolling."""
    match = _VIEWPORT_RE.search(failure.error_message)
    if not match:
        return []
    target = f" ({failure.locator})" if failure.locator else ""
    return [
        Label(
            rule_name="scrolling_viewport",
            aspect=Aspect.AUTOMATION_FRAMEWORK,
            category="Framework scrolling behavior",
            evidence=f"{match.group(0)}{target}",
            suggested_fix=(
                "Scroll the container/page to trigger lazy reveal before clicking "
                "(e.g. scrollIntoViewIfNeeded() or window.scrollTo)."
            ),
            weight=1.0,
            signals=2,
        )
    ]


def rule_interaction_readiness(failure: Failure) -> list[Label]:
    """Detect actionability failures where dependent UI has not stabilized yet."""
    match = _READINESS_RE.search(failure.error_message)
    if not match:
        return []
    reason = match.group(1)
    target = failure.locator or "target element"
    labels = [
        Label(
            rule_name="interaction_readiness",
            aspect=Aspect.TEST_SCRIPT_DESIGN,
            category="Interaction readiness",
            evidence=f"{reason} ({target})",
            suggested_fix=(
                "Await dependent UI readiness before acting "
                "(e.g. await expect(locator).toBeEnabled())."
            ),
            weight=1.0,
            signals=2,
        )
    ]
    if "not stable" in reason.lower():
        labels.append(
            Label(
                rule_name="interaction_readiness_framework_wait",
                aspect=Aspect.AUTOMATION_FRAMEWORK,
                category="Framework wait behavior",
                evidence=f"Layout instability during wait: {reason}",
                suggested_fix="Wait for animations/layout transitions to settle before clicking.",
                weight=0.6,
                signals=1,
            )
        )
    return labels


def rule_cross_window_tab(failure: Failure) -> list[Label]:
    """Detect failures spanning popups, new tabs, or closed browser pages/contexts."""
    combined = "\n".join([failure.error_message, failure.failed_step or ""])
    match = _CROSS_TAB_RE.search(combined)
    if not match:
        return []
    return [
        Label(
            rule_name="cross_window_tab",
            aspect=Aspect.TEST_SCRIPT_DESIGN,
            category="Cross-window/tab interaction",
            evidence=match.group(1).strip(),
            suggested_fix=(
                "Wait for the popup with an adequate timeout and await popup.waitForLoadState() "
                "before asserting."
            ),
            weight=1.0,
            signals=2,
        )
    ]


def rule_test_data_specificity(failure: Failure) -> list[Label]:
    """Detect assertions tied to hardcoded dates, timestamps, or relative times."""
    expected, received = _extract_expected_received(failure.error_message)
    if not expected or received is None:
        return []
    date_match = _DATE_OR_REL_TIME_RE.search(expected)
    if not date_match:
        return []
    return [
        Label(
            rule_name="test_data_specificity",
            aspect=Aspect.TEST_SCRIPT_DESIGN,
            category="Test data specificity",
            evidence=(
                f"Expected '{expected}' vs Received '{received}' (token: {date_match.group(0)})"
            ),
            suggested_fix=(
                "Replace hardcoded dates/relative times with a frozen clock "
                "(page.clock) or pattern-based assertion."
            ),
            weight=1.0,
            signals=2,
        )
    ]


def rule_workflow_alignment(failure: Failure) -> list[Label]:
    """Detect scripts out of sync with changed workflows, URLs, or new prerequisite steps."""
    expected, received = _extract_expected_received(failure.error_message)
    if received and _WORKFLOW_GATE_RE.search(received):
        return [
            Label(
                rule_name="workflow_alignment_gate",
                aspect=Aspect.TEST_SCRIPT_DESIGN,
                category="Alignment with application logic",
                evidence=f"Prerequisite/validation message received: '{received}'",
                suggested_fix=(
                    "Update the test workflow to complete the new prerequisite step "
                    "before asserting the final state."
                ),
                weight=1.0,
                signals=2,
            )
        ]

    if re.search(
        r'Expect\s+"(?:toHaveURL|toHaveTitle)"|toHaveURL\(|toHaveTitle\(',
        failure.error_message,
    ):
        detail = (
            f"Expected '{expected}' vs Received '{received}'" if expected else "URL/title mismatch"
        )
        return [
            Label(
                rule_name="workflow_alignment_nav",
                aspect=Aspect.TEST_SCRIPT_DESIGN,
                category="Alignment with application logic",
                evidence=detail,
                suggested_fix=(
                    "Verify whether the app navigation flow changed and update the assertion."
                ),
                weight=0.9,
                signals=1,
            )
        ]
    return []


def rule_business_assertion_defect(failure: Failure) -> list[Label]:
    """Detect wrong business values when the target element WAS found."""
    msg = failure.error_message
    if "<element(s) not found>" in msg or "element(s) not found" in msg.lower():
        return []
    expected, received = _extract_expected_received(msg)
    if not expected or not received:
        return []
    if _DATE_OR_REL_TIME_RE.search(expected):
        return []
    if _WORKFLOW_GATE_RE.search(received):
        return []
    if "resolved to " not in msg.lower():
        # Plain unit-style numeric mismatch (toBe/toEqual) also counts when present.
        if not re.search(r"\b(?:toBe|toEqual)\b", msg):
            return []

    exp_nums = _BUSINESS_NUM_RE.findall(expected)
    rec_nums = _BUSINESS_NUM_RE.findall(received)
    if exp_nums and rec_nums and exp_nums != rec_nums:
        return [
            Label(
                rule_name="business_assertion_defect",
                aspect=Aspect.APP_DEFECT,
                category="Wrong business result",
                evidence=f"Expected '{expected}' vs Received '{received}' (element found)",
                suggested_fix=(
                    "File a bug: the element rendered but returned a wrong business value."
                ),
                weight=1.1,
                signals=2,
            )
        ]
    return []


def rule_fragile_locator(failure: Failure) -> list[Label]:
    """Detect timeouts on brittle structural CSS/XPath locators."""
    if not failure.locator or not _is_fragile_locator(failure.locator):
        return []
    if "waiting for " not in failure.error_message.lower():
        return []
    return [
        Label(
            rule_name="fragile_locator",
            aspect=Aspect.TEST_SCRIPT_DESIGN,
            category="Element locator design",
            evidence=f"Fragile locator timed out: {failure.locator}",
            suggested_fix=(
                "Replace structural CSS/nth-child/XPath selectors with getByRole() or data-testid."
            ),
            weight=1.0,
            signals=2,
        )
    ]


def rule_incidental_gui_update(failure: Failure) -> list[Label]:
    """Detect timeouts where a renamed label, text, or CSS class exists in the DOM snapshot."""
    locator = failure.locator
    if not locator or _is_fragile_locator(locator):
        return []
    if "waiting for " not in failure.error_message.lower():
        return []
    if _IFRAME_RE.search(locator):
        return []
    if _READINESS_RE.search(failure.error_message) or _INTERCEPT_RE.search(failure.error_message):
        return []
    if _VIEWPORT_RE.search(failure.error_message):
        return []

    trace = failure.trace_data

    # 1) Role locator with accessible name changed (synonym or fuzzy match on same role).
    role_match = _ROLE_LOCATOR_RE.search(locator)
    if role_match:
        role, name = role_match.group(1).lower(), role_match.group(2)
        same_role_names = [
            cand_name
            for cand_role, cand_name in trace.dom_roles
            if cand_role.lower() == role and cand_name and cand_name.lower() != name.lower()
        ]
        for cand_name in same_role_names:
            if _is_fuzzy_match(name, cand_name):
                return [
                    Label(
                        rule_name="incidental_gui_update_role",
                        aspect=Aspect.WEB_APP_COMPLEXITY,
                        category="Incidental GUI update",
                        evidence=f"Role '{role}' name '{name}' missing; DOM has '{cand_name}'",
                        suggested_fix=(
                            f"Use getByRole('{role}', {{ name: /{name}|{cand_name}/i }}) "
                            "or add a stable data-testid."
                        ),
                        weight=1.0,
                        signals=2,
                    )
                ]
        for cand_text in trace.dom_texts:
            if _is_fuzzy_match(name, cand_text):
                return [
                    Label(
                        rule_name="incidental_gui_update_text",
                        aspect=Aspect.WEB_APP_COMPLEXITY,
                        category="Incidental GUI update",
                        evidence=f"Label '{name}' missing; DOM has similar text '{cand_text}'",
                        suggested_fix=(
                            f"Use getByRole('{role}', {{ name: /{name}|{cand_text}/i }}) "
                            "or add a stable data-testid."
                        ),
                        weight=1.0,
                        signals=2,
                    )
                ]

    # 2) Text/label/placeholder locator with a close match in DOM text.
    text_match = _TEXT_LOCATOR_RE.search(locator)
    if text_match:
        target = text_match.group(1)
        for cand_text in trace.dom_texts:
            if _is_fuzzy_match(target, cand_text):
                return [
                    Label(
                        rule_name="incidental_gui_update_text",
                        aspect=Aspect.WEB_APP_COMPLEXITY,
                        category="Incidental GUI update",
                        evidence=f"Text '{target}' missing; DOM has similar text '{cand_text}'",
                        suggested_fix=(
                            "Switch to a resilient role/data-testid or match "
                            f"/{target}|{cand_text}/i."
                        ),
                        weight=1.0,
                        signals=2,
                    )
                ]

    # 3) Single CSS class locator with a fuzzy or token-synonym renamed class in DOM.
    class_match = _CLASS_LOCATOR_RE.search(locator)
    if class_match:
        target_cls = class_match.group(1)
        best_cls: str | None = None
        best_score = 0.0
        best_reason = ""
        for cand_cls in trace.dom_classes:
            if cand_cls == target_cls:
                continue
            ratio = difflib.SequenceMatcher(None, target_cls.lower(), cand_cls.lower()).ratio()
            token_score = _class_token_similarity(target_cls, cand_cls)
            if ratio >= 0.65 and ratio >= token_score and ratio > best_score:
                best_score = ratio
                best_cls = cand_cls
                best_reason = f"similarity {ratio:.2f}"
            elif token_score >= 0.5 and token_score > best_score:
                best_score = token_score
                best_cls = cand_cls
                best_reason = f"token/synonym overlap {token_score:.2f}"
        if best_cls:
            return [
                Label(
                    rule_name="incidental_gui_update_class",
                    aspect=Aspect.WEB_APP_COMPLEXITY,
                    category="Incidental GUI update",
                    evidence=(
                        f"Class '.{target_cls}' missing; DOM has '.{best_cls}' ({best_reason})"
                    ),
                    suggested_fix=(
                        "Avoid coupling tests to CSS classes; use getByRole() or data-testid "
                        f"(currently '.{best_cls}')."
                    ),
                    weight=1.0,
                    signals=2,
                )
            ]

    return []


def _class_token_similarity(left: str, right: str) -> float:
    """Measure overlap between kebab/snake class tokens, allowing UI synonym pairs."""
    left_tokens = [tok for tok in re.split(r"[-_]+", left.lower()) if tok]
    right_tokens = [tok for tok in re.split(r"[-_]+", right.lower()) if tok]
    if len(left_tokens) < 2 or len(right_tokens) < 2:
        return 0.0
    matched = 0
    for tok in left_tokens:
        if any(tok == other or _is_synonym_pair(tok, other) for other in right_tokens):
            matched += 1
    return matched / max(len(left_tokens), len(right_tokens))


RULES: tuple[RuleFn, ...] = (
    rule_server_5xx,
    rule_http_4xx,
    rule_uncaught_page_error,
    rule_external_dns_failure,
    rule_strict_mode_violation,
    rule_iframe_complexity,
    rule_shadow_dom,
    rule_pointer_intercepted,
    rule_scrolling_viewport,
    rule_interaction_readiness,
    rule_cross_window_tab,
    rule_test_data_specificity,
    rule_workflow_alignment,
    rule_business_assertion_defect,
    rule_fragile_locator,
    rule_incidental_gui_update,
)


def apply_rules(failure: Failure) -> list[Label]:
    """Run every deterministic rule against a failure and collect all matched labels."""
    labels: list[Label] = []
    for rule in RULES:
        labels.extend(rule(failure))
    return labels
