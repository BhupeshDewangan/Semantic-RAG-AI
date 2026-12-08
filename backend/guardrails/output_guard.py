"""Output guardrails: run on every answer (fresh from Gemini, or served from the cache)."""
import re

from backend import tracing
from backend.config import settings
from backend.guardrails import pii
from backend.guardrails.common import CANARY, Verdict, log_event, mode

REFUSAL = "I can't share that response because it may expose confidential information. Please ask something else."

# Identifiers that are masked in answers. Phone numbers and emails are left alone, because your own
# documents often legitimately contain them and you may be asking for exactly that.
_MASK_IN_OUTPUT = ["secret", "card", "aadhaar", "pan"]
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")  # markdown images can leak data through their URL


def _configured_secrets() -> list[str]:
    values = (settings.gemini_api_key, settings.qdrant_api_key, settings.upstash_redis_rest_token,
              settings.jwt_secret)
    return [v for v in values if v and len(v) >= 8]


@tracing.traced("output_guard", "tool")
def check_output(text: str, user_id: str = "?") -> Verdict:
    m = mode()
    v = Verdict(text)
    if m == "off":
        return v

    # hard leaks: our own secrets or the hidden marker from the system prompt
    if CANARY in text:
        v.rules.append("system_prompt_leak")
    if any(secret in text for secret in _configured_secrets()):
        v.rules.append("secret_leak")
    if v.rules and m == "block":
        v.blocked, v.message = True, REFUSAL
        log_event(user_id, "output", v.rules)
        return v
    if v.rules:
        v.notes.append("Guardrail (warn mode): this answer may contain confidential information.")

    if m != "block":
        found = pii.find(text, _MASK_IN_OUTPUT)
        if found:
            v.notes.append(f"Guardrail (warn mode): this answer contains sensitive data ({', '.join(found)}).")
        return v

    # soft problems: fix them and tell the user
    masked, found = pii.mask(text, _MASK_IN_OUTPUT)
    if found:
        v.text = masked
        v.rules.append("sensitive_data_masked")
        v.notes.append(f"Sensitive data ({', '.join(found)}) was hidden in this answer.")
    cleaned = _IMAGE.sub("[image removed]", v.text)
    if cleaned != v.text:
        v.text = cleaned
        v.rules.append("image_removed")
        v.notes.append("An embedded image link was removed from this answer.")
    return v
