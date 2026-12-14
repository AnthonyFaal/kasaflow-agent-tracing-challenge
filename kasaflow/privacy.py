"""Redaction for anything KasaFlow attaches to a trace by hand.

Sentry's ``data_collection`` option does not touch attributes that are set manually
on spans, so every manual attribute passes through :func:`scrub` first. The rules
are deliberately conservative: they remove contact details, credentials and precise
address detail while leaving area names (Madina, Oyarifa) intact so traces stay
useful for debugging.
"""

from __future__ import annotations

import json
import re
from typing import Any

REDACTED = "[REDACTED]"

# Order matters: specific patterns run before generic digit patterns.
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"https?://[0-9a-f]{16,}(?::[^@\s]*)?@[\w.-]+/\d+", re.I), "[REDACTED_DSN]"),
    (re.compile(r"(?i)\b(authorization|proxy-authorization|x-api-key|cookie|set-cookie)\s*[:=]\s*[^\r\n]+"),
     r"\1: [REDACTED]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer [REDACTED]"),
    (re.compile(r"\bgsk_[A-Za-z0-9]{10,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{10,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)\b(api[_-]?key|secret|access[_-]?token|auth[_-]?token|token|passwd|password|pwd|pin)\b(\s*[:=]\s*)[^\s,;&\"']+"),
     r"\1\2[REDACTED]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
    # Ghana Card (GHA-123456789-0) and Ghana Post digital addresses (GA-123-4567).
    (re.compile(r"\bGHA-\d{9}-\d\b", re.I), "[REDACTED_ID]"),
    (re.compile(r"\b[A-Z]{2}-\d{3,4}-\d{3,4}\b"), "[REDACTED_DIGITAL_ADDRESS]"),
    # Phone numbers: Ghana local/international formats, then generic international.
    (re.compile(r"(?<![\w.])(?:\+233|00233|0)[\s.-]?\d{2}[\s.-]?\d{3}[\s.-]?\d{4}(?![\w])"), "[REDACTED_PHONE]"),
    (re.compile(r"(?<![\w.])\+\d[\d\s().-]{7,}\d(?![\w])"), "[REDACTED_PHONE]"),
    # Card / account-like digit runs.
    (re.compile(r"(?<![\w.])(?:\d[ -]?){12,19}(?![\w])"), "[REDACTED_NUMBER]"),
    # GPS coordinates.
    (re.compile(r"-?\d{1,3}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}"), "[REDACTED_COORDINATES]"),
    # House / plot / flat numbers (must contain a digit, so "room for a parcel" is untouched).
    (re.compile(r"(?i)\b(?:house|h/?\s?no|plot|flat|apt|apartment|suite|room)\.?\s*(?:no\.?|number|#)?\s*[A-Za-z]?\d[\w/-]{0,6}\b"),
     "[REDACTED_ADDRESS_DETAIL]"),
]

_SENSITIVE_KEY_PARTS = (
    "phone", "mobile", "msisdn", "momo", "email", "password", "passwd", "secret", "token",
    "api_key", "apikey", "authorization", "cookie", "ghana_card", "national_id", "ssn",
    "card_number", "account_number", "customer_id", "dsn",
)


def _sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def scrub_text(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def scrub(value: Any, _depth: int = 0) -> Any:
    """Return a redacted copy of ``value`` (strings, lists, tuples and dicts are walked)."""
    if _depth > 12:
        return REDACTED
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, (list, tuple)):
        return [scrub(item, _depth + 1) for item in value]
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            cleaned[key_text] = REDACTED if _sensitive_key(key_text) and item not in (None, "") else scrub(item, _depth + 1)
        return cleaned
    return value


def safe_json(value: Any) -> str:
    """Redact, then serialise to the JSON string form Sentry span attributes require."""
    return json.dumps(scrub(value), ensure_ascii=False, default=str)
