"""Shared pieces of the input/output guardrails."""
import logging
import re
import secrets
import unicodedata
from dataclasses import dataclass, field

from backend.config import settings

log = logging.getLogger("guardrails")

# A random marker placed in the system prompt. If it ever shows up in an answer, the prompt leaked.
CANARY = "guard-" + secrets.token_hex(6)


@dataclass
class Verdict:
    text: str                                          # text to carry on with (may have been masked)
    blocked: bool = False
    rules: list[str] = field(default_factory=list)     # which rules fired
    notes: list[str] = field(default_factory=list)     # warnings that are safe to show the user
    message: str = ""                                  # refusal shown to the user when blocked


def mode() -> str:
    """block = enforce, warn = only report, off = disabled. Unknown values fall back to block."""
    m = settings.guardrails_mode.strip().lower()
    return m if m in ("block", "warn", "off") else "block"


def normalize(text: str) -> str:
    """Make a copy of the text that is hard to disguise: fullwidth letters, zero-width characters
    and odd spacing are removed. Only used for matching; the original text is never altered."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", text).strip().lower()


def log_event(user_id: str, stage: str, rules: list[str]) -> None:
    """Security events go to the server log. The offending text itself is never logged."""
    log.warning("guardrail blocked | user=%s stage=%s rules=%s", user_id, stage, ",".join(rules))
