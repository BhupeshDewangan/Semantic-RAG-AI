"""Finds and masks sensitive identifiers with simple, fast rules (no heavy local models)."""
import re

ORDER = ["secret", "card", "aadhaar", "pan", "email", "phone"]

_PATTERNS = {
    "secret": re.compile(
        r"AIza[0-9A-Za-z_\-]{35}|lsv2_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"
        r"|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"
        r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "card": re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
    "aadhaar": re.compile(r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)"),
    "pan": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)"),
}


def _luhn_ok(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


def mask(text: str, kinds=ORDER) -> tuple[str, list[str]]:
    """Replace sensitive values with [KIND]. Returns (masked_text, kinds_found)."""
    found: set[str] = set()
    for kind in ORDER:
        if kind not in kinds:
            continue

        def repl(m, kind=kind):
            if kind == "card" and not _luhn_ok(m.group(0)):  # random digit runs are not cards
                return m.group(0)
            found.add(kind)
            return f"[{kind.upper()}]"

        text = _PATTERNS[kind].sub(repl, text)
    return text, [k for k in ORDER if k in found]


def find(text: str, kinds=ORDER) -> list[str]:
    return mask(text, kinds)[1]
