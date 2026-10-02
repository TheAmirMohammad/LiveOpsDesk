"""Personal-data minimisation: redact before anything is logged, stored or sent to a model."""

import hashlib
import re

_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b"), "[iban]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[card]"),
    (re.compile(r"\+?\d[\d ()/-]{8,}\d"), "[phone]"),
    (re.compile(r"\b[Pp]-\d{3,}\b"), "[player]"),
]


def redact(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


def pseudonym(value: str | None) -> str | None:
    """Stable short hash so logs can correlate a player without storing the id."""
    return hashlib.sha256(value.encode()).hexdigest()[:12] if value else None
