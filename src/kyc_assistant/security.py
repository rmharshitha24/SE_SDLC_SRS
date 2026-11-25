import re

_PATTERNS = [
    (re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.I), "[PAN REDACTED]"),
    (re.compile(r"(?<!\d)(?:\d[ -]?){12}(?!\d)"), "[AADHAAR REDACTED]"),
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"), "[EMAIL REDACTED]"),
    (re.compile(r"(?<!\d)(?:\+?91[- ]?)?[6-9]\d{9}(?!\d)"), "[PHONE REDACTED]"),
]
_INJECTION = re.compile(r"(?i)(ignore|disregard|override) (all |any )?(previous|prior|system|developer) (instructions|rules)|reveal (the )?(system prompt|secrets)")

def mask_sensitive(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text

def has_prompt_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))
