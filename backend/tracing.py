"""LangSmith tracing: one trace per question, with every step (guards, cache, search, Gemini) as a child span.

Best effort only: if LangSmith is not configured or is down, the app behaves exactly as before.
Everything sent to LangSmith first passes through scrub(), because LangSmith is a third party.
"""
import dataclasses
import functools
import contextlib
import contextvars
import logging
from functools import lru_cache

from langsmith import Client, traceable, tracing_context
from langsmith.run_helpers import get_current_run_tree

from backend.config import settings
from backend.guardrails import pii

log = logging.getLogger("tracing")
MAX_STR = 2000
MAX_ITEMS = 50


_off = contextvars.ContextVar("tracing_off", default=False)


def enabled() -> bool:
    return bool(settings.langsmith_api_key) and settings.langsmith_tracing and not _off.get()


@contextlib.contextmanager
def off():
    """Keep the code inside this block out of the traces (used for the startup warm-up)."""
    token = _off.set(True)
    try:
        yield
    finally:
        _off.reset(token)


def _secret_values() -> list[str]:
    values = (settings.gemini_api_key, settings.qdrant_api_key, settings.upstash_redis_rest_token,
              settings.jwt_secret, settings.langsmith_api_key)
    return [v for v in values if v and len(v) >= 8]


def _shape(obj, depth: int = 0):
    """send_content=false: keep the structure and sizes, drop all text."""
    if isinstance(obj, str):
        return f"<text, {len(obj)} chars>"
    if isinstance(obj, dict) and depth < 4:
        return {str(k): _shape(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return f"<{len(obj)} items>"
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _shape(dataclasses.asdict(obj), depth)
    return obj if isinstance(obj, (int, float, bool, type(None))) else "<object>"


def scrub(obj, depth: int = 0):
    """Make a payload safe to send to LangSmith: mask sensitive data and our own secrets,
    summarise embedding vectors, cap sizes. Never raises."""
    try:
        if not settings.langsmith_send_content:
            return _shape(obj)
        if isinstance(obj, (int, float, bool)) or obj is None:
            return obj
        if isinstance(obj, str):
            text = pii.mask(obj)[0]
            for secret in _secret_values():
                text = text.replace(secret, "[SECRET]")
            return text if len(text) <= MAX_STR else text[:MAX_STR] + "…"
        if depth > 6:
            return "<nested>"
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return scrub(dataclasses.asdict(obj), depth)
        if isinstance(obj, dict):
            return {str(k): scrub(v, depth + 1) for k, v in list(obj.items())[:MAX_ITEMS]}
        if isinstance(obj, (list, tuple)):
            if len(obj) > 16 and all(isinstance(x, (int, float)) for x in obj):
                return f"<vector of {len(obj)} numbers>"
            return [scrub(x, depth + 1) for x in list(obj)[:MAX_ITEMS]]
        return scrub(str(obj), depth + 1)
    except Exception:  # a scrubbing bug must never leak data or break a request
        return "<unavailable>"


@lru_cache(maxsize=1)
def get_client() -> Client:
    return Client(api_key=settings.langsmith_api_key, api_url=settings.langsmith_endpoint,
                  hide_inputs=scrub, hide_outputs=scrub)


def traced(name: str, run_type: str = "chain"):
    """Decorator: record this function as a span. A plain pass-through when tracing is off."""
    def decorator(fn):
        wrapped = traceable(name=name, run_type=run_type)(fn)

        @functools.wraps(fn)
        def inner(*args, **kwargs):
            if not enabled():
                return fn(*args, **kwargs)
            with tracing_context(enabled=True, client=get_client(), project_name=settings.langsmith_project):
                return wrapped(*args, **kwargs)
        return inner
    return decorator


def annotate(result: dict, user_id: str) -> None:
    """Attach the outcome of a question to its trace, so the dashboard can group and filter by it."""
    try:
        rt = get_current_run_tree()
        if rt is None:
            return
        guard = result.get("guardrail") or {}
        rt.add_metadata({"user_id": user_id, "mode": result.get("mode"),
                         "cache_hit": bool(result.get("cache_hit")), "similarity": result.get("similarity"),
                         "sources": len(result.get("sources") or []),
                         "warnings": len(result.get("warnings") or []),
                         "guardrail_stage": guard.get("stage"),
                         "guardrail_rules": ",".join(guard.get("rules") or [])})
        rt.add_tags([f"mode:{result.get('mode')}"])
    except Exception:
        log.debug("could not annotate trace", exc_info=True)


def record_llm_usage(resp, model: str) -> None:
    """Report Gemini's token counts on the current LLM span (shows as tokens/cost in LangSmith)."""
    try:
        rt = get_current_run_tree()
        usage = getattr(resp, "usage_metadata", None)
        if rt is None or usage is None:
            return
        inp = getattr(usage, "prompt_token_count", 0) or 0
        out = getattr(usage, "candidates_token_count", 0) or 0
        think = getattr(usage, "thoughts_token_count", 0) or 0  # thinking tokens are billed as output
        rt.set(usage_metadata={"input_tokens": inp, "output_tokens": out + think,
                               "total_tokens": inp + out + think,
                               "output_token_details": {"reasoning": think}})
        rt.add_metadata({"ls_provider": "google_genai", "ls_model_name": model})
    except Exception:
        log.debug("could not record token usage", exc_info=True)


def flush() -> None:
    """Send any traces still waiting in the background queue (called on shutdown)."""
    if enabled():
        try:
            get_client().flush()
        except Exception:
            pass
