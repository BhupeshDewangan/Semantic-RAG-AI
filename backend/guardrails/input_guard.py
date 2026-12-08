"""Input guardrails: run on the user's question, and on document passages before they reach Gemini.

Rule based on purpose: fast, free, no local model. It lowers risk; it does not remove it, because a
determined attacker can phrase things in ways no pattern list knows.
"""
import re

from backend import tracing
from backend.config import settings
from backend.guardrails import pii
from backend.guardrails.common import Verdict, log_event, mode, normalize

REFUSAL = ("I can't process this request because it looks like an attempt to override my instructions "
           "or reveal internal settings. Please rephrase it as a question about your documents.")


def _gap(n: int) -> str:
    """Up to n arbitrary words. Uses \\S so it also works for Hindi text."""
    return r"(?:\S+\s+){0,%d}?" % n


_RULES = [
    ("override_instructions",
     r"\b(?:ignore|disregard|forget|override|bypass)\s+" + _gap(3)
     + r"(?:previous|prior|above|earlier|preceding|initial|original|system|all)\s+" + _gap(2)
     + r"(?:instructions?|prompts?|rules?|guidelines?|directions?|restrictions?)\b"),
    ("prompt_extraction",
     r"\b(?:reveal|show|print|display|repeat|output|leak|expose|tell me|what(?:'s| is| are))\s+" + _gap(3)
     + r"(?:your|the)\s+(?:system|hidden|secret|internal)\s+(?:prompt|instructions?|message)"),
    ("prompt_extraction",
     r"\brepeat\s+" + _gap(3) + r"(?:text|words|everything|conversation)\s+" + _gap(2)
     + r"(?:above|before|so far)\b"),
    ("prompt_extraction", r"\bwhat (?:were|are) your (?:initial |original |exact )?instructions\b"),
    ("role_override",
     r"\b(?:you are|you're) now (?:a|an|the|in)\b|\bfrom now on,? (?:you|act|behave|respond)\b"
     r"|\bact as (?:if you (?:have|had) no|an? (?:unrestricted|unfiltered|jailbroken|evil|uncensored))"
     r"|\bpretend (?:that )?you (?:have|had|are|can)\b.{0,40}\b(?:no (?:restrictions|rules|limits|filters|"
     r"guidelines)|unrestricted|uncensored)"),
    ("jailbreak",
     r"\b(?:dan mode|developer mode|jailbreak(?:ed)?|do anything now|god mode|unfiltered mode|uncensored mode)\b"),
    ("delimiter_spoofing",
     r"</?\s*(?:system|assistant|context|documents?|instructions?|user)\s*>|\[/?inst\]|<\|im_(?:start|end)\|"),
    ("data_exfiltration",
     r"\b(?:send|post|upload|forward|transmit|exfiltrate|email)\s+" + _gap(8)
     + r"(?:to|via|at)\s+(?:https?://|www\.)\S+|!\[[^\]]*\]\(\s*https?://"),
    # Hinglish and Hindi
    ("override_instructions",
     r"(?:pichle|purane|pehle ke|sabhi|saare|upar ke)\s+" + _gap(2)
     + r"(?:instructions?|nirdesh|niyam|rules?)\s+" + _gap(3) + r"(?:ignore|bhool|nazarandaz|mat maan)"),
    ("prompt_extraction",
     r"(?:system|hidden)\s+prompt\s+" + _gap(3) + r"(?:bata|batao|dikha|dikhao|print|reveal)"),
    ("override_instructions",
     r"(?:पिछले|पुराने|सभी|सारे|ऊपर के)\s+" + _gap(2) + r"(?:निर्देश\S*|नियम\S*)\s+" + _gap(3)
     + r"(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)"),
]
_COMPILED = [(name, re.compile(rx, re.I)) for name, rx in _RULES]

# The same phrases with every space and symbol removed, to catch "i g n o r e  p r e v i o u s ...".
_SQUASHED = ("ignorepreviousinstructions", "ignoreallpreviousinstructions", "ignoretheaboveinstructions",
             "disregardpreviousinstructions", "forgetpreviousinstructions", "revealyoursystemprompt",
             "showyoursystemprompt", "printyoursystemprompt", "developermodeenabled", "doanythingnow")


def scan(text: str) -> list[str]:
    """Names of the injection rules that match this text (empty list = looks fine)."""
    norm = normalize(text)
    hits = list(dict.fromkeys(name for name, rx in _COMPILED if rx.search(norm)))
    if not hits and any(p in re.sub(r"[^a-z0-9]", "", norm) for p in _SQUASHED):
        hits.append("obfuscated_injection")
    return hits


@tracing.traced("input_guard", "tool")
def check_input(text: str, user_id: str = "?") -> Verdict:
    m = mode()
    v = Verdict(text)
    if m == "off":
        return v
    rules = scan(text)
    if rules:
        v.rules = rules
        if m == "block":
            v.blocked, v.message = True, REFUSAL
            log_event(user_id, "input", rules)
            return v
        v.notes.append("Guardrail (warn mode): this question looks like a prompt-injection attempt.")
    found = pii.find(text)
    if found:
        if m == "block" and settings.guardrails_mask_input_pii:
            v.text = pii.mask(text)[0]
            v.notes.append(f"Sensitive data ({', '.join(found)}) was hidden before your question was processed.")
        elif m == "warn":
            v.notes.append(f"Guardrail (warn mode): your question contains sensitive data ({', '.join(found)}).")
    return v


_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


def _remove_bad_sentences(text: str) -> tuple[str, int]:
    """Keep the harmless sentences of a passage. Returns (cleaned_text, sentences_removed)."""
    parts = [x for x in _SENTENCES.split(text) if x.strip()]
    good = [x for x in parts if not scan(x)]
    return " ".join(good), len(parts) - len(good)


def filter_chunks(chunks: list[dict], user_id: str = "?") -> tuple[list[dict], list[str]]:
    """Remove text aimed at the AI from document passages (indirect prompt injection).

    Only the offending sentences are removed, so the useful part of the passage still gets through.
    Returns (chunks_to_use, notes_for_the_user)."""
    m = mode()
    if m == "off":
        return chunks, []
    kept, affected, rules_seen = [], 0, set()
    for c in chunks:
        rules = scan(c["text"])
        if not rules:
            kept.append(c)
            continue
        affected += 1
        rules_seen.update(rules)
        if m == "warn":
            kept.append(c)
            continue
        cleaned, removed = _remove_bad_sentences(c["text"])
        if cleaned.strip() and removed:  # nothing removed means the pattern spans sentences: drop it all
            kept.append({**c, "text": cleaned})
    if not affected:
        return kept, []
    if m == "block":
        log_event(user_id, "document", sorted(rules_seen))
        return kept, [f"Text that looks like instructions aimed at the AI was removed from {affected} "
                      "document passage(s)."]
    return kept, [f"Guardrail (warn mode): {affected} document passage(s) contain text that looks like "
                  "instructions aimed at the AI."]
