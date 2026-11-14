"""
redaction.py — PII redaction for the structured log pipeline (Tier1).

Run as a structlog processor *before* the renderer. It:
  1. Recursively replaces values under PII-sounding keys (emails, phones,
     aadhaar, PAN, account/card numbers, passwords/tokens/secrets, …).
  2. Regex-masks common PII inside arbitrary string values (emails, Indian
     phone numbers, Aadhaar, PAN) so values hiding in prose or dicts without
     PII key names are caught too.

Companion logging policy (see docs/compliance.md):
  * Never log request bodies — log ids, not payloads.
  * If a route MUST surface part of a body in a log line, copy the field into
    an explicitly-named, allowed key and let this processor mask the rest.
  * Keep failure messages terse: an exception repr may still contain values
    that no regex heuristic can know are PII; prefer logging entity ids.

Extend _PII_KEYS or _PII_PATTERNS for fields you want handled by default.
"""
from __future__ import annotations

import re
from typing import Any

from structlog.types import EventDict, WrappedLogger

# ── Key-name matches: value replaced wholesale with [REDACTED] ────────────────
_PII_KEY_FRAGMENTS: tuple[str, ...] = (
    "email", "phone", "mobile", "contact",
    "aadhaar", "aadhar", "uid", "pan",
    "account_no", "account_number", "accountnum", "card_no", "card_number", "cvv",
    "password", "passwd", "pwd", "token", "secret", "api_key", "apikey", "api-key",
    "authorization", "ssn", "passport", "voter_id",
    "dob", "date_of_birth",
    "diagnosis", "medical_record", "health_status", "lab_result",
    "mother_name", "father_name", "spouse_name", "guardian_name",
)

_RAW_VALUE_KEYS = {"password", "token", "secret", "authorization", "api_key", "apikey"}

_REDACTED = "[REDACTED]"


def _matches_pii_key(key: str) -> bool:
    k = key.lower()
    return any(frag in k for frag in _PII_KEY_FRAGMENTS)


# ── Value regex: masks PII appearing inside arbitrary strings ──────────────────
def _mask_email(match: re.Match) -> str:
    return "***@" + match.group(1)  # keep the domain for ops triage


def _mask_phone(match: re.Match) -> str:
    # keep last 2 digits so support can confirm which number was used
    return "[PHONE:**" + match.group(0)[-2:] + "]"


_PII_PATTERNS: tuple[tuple[str, str], ...] = (
    # email
    (r"(?i)[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})", "email"),
    # Indian PAN  ABCDE1234F
    (r"(?<![A-Z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Z0-9])", "pan"),
    # Aadhaar  1234 5678 9012 (spaces, dashes, or none)
    (r"(?<![0-9])(?:[0-9]{4}[- ]?){2}[0-9]{4}(?![0-9])", "aadhaar"),
    # Indian mobile: optional 91/0 prefix, 10 digits starting 6-9
    (r"(?<![0-9])(?:(?:\+?91|0)[- .]?)?[6-9][0-9]{9}(?![0-9])", "phone"),
)

_PII_RES = [(re.compile(p), kind) for p, kind in _PII_PATTERNS]


def _mask_string(value: str) -> str:
    masked = _PII_RES[0][0].sub(_mask_email, value)
    for pattern, kind in _PII_RES[1:]:
        if kind == "phone":
            masked = pattern.sub(_mask_phone, masked)
        elif kind == "pan":
            masked = pattern.sub("[PAN:***]", masked)
        else:  # aadhaar
            masked = pattern.sub("[AADHAAR:***]", masked)
    return masked


def _redact(value: Any, key: str = "", depth: int = 0) -> Any:
    """Recursively redact a value pulled from a log event."""
    if depth > 10:
        return value

    if _matches_pii_key(key):
        return _REDACTED

    if isinstance(value, dict):
        return {k: _redact(v, str(k), depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(v, "", depth + 1) for v in value]
    if isinstance(value, str):
        if _RAW_VALUE_KEYS and key.lower() in _RAW_VALUE_KEYS:
            return _REDACTED
        return _mask_string(value)
    return value


def redact_pii(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Structlog processor — masks PII in log events before rendering."""
    return {k: _redact(v, str(k)) for k, v in event_dict.items()}