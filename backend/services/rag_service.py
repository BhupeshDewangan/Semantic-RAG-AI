"""The whole question flow, with guardrails and the fallbacks you asked for:

input guard -> (follow-up -> standalone question) -> cache -> (miss) Qdrant -> document guard
            -> Gemini with docs | general -> output guard -> save to cache.
"""
from backend import tracing
from backend.errors import ContentBlocked
from backend.guardrails import input_guard, output_guard
from backend.guardrails.common import Verdict, log_event
from backend.services import embedding_service, llm_service, qdrant_service, redis_cache

FOLLOWUP_MAX_WORDS = 12  # longer questions are assumed to be self-contained (saves a Gemini call)
SAFETY_FILTER_MESSAGE = ("Gemini's safety filter declined to answer this request. "
                         "Please rephrase it or ask something else.")


_FOLLOWUP_OPENERS = ("and", "also", "but", "so", "then", "what about", "how about", "why", "what else",
                     "aur", "phir", "और", "तो", "फिर")
_REFERENCE_WORDS = {"it", "its", "they", "them", "their", "this", "that", "these", "those", "he", "she", "him",
                    "her", "his", "there", "iska", "uska", "isme", "usme", "iske", "uske", "ye", "yeh", "woh",
                    "wo", "इसका", "उसका", "इसमें", "उसमें", "यह", "वह"}


def _looks_like_followup(question: str) -> bool:
    """Only follow-ups need the chat history to be understood. A self-contained question is used as it is,
    which saves a Gemini call and lets it hit the cache."""
    words = [w.strip("?.,!;:\"'") for w in question.lower().split()]
    if len(words) > FOLLOWUP_MAX_WORDS:
        return False
    text = " ".join(words)
    return (len(words) <= 3 or any(text == o or text.startswith(o + " ") for o in _FOLLOWUP_OPENERS)
            or any(w in _REFERENCE_WORDS for w in words))


def _source_view(chunks: list[dict]) -> list[dict]:
    return [{"filename": c["filename"], "chunk_index": c["chunk_index"], "score": c["score"],
             "snippet": c["text"][:300]} for c in chunks]


def _msg(e: Exception) -> str:
    return getattr(e, "message", str(e))


def _blocked(stage: str, message: str, rules: list[str], warnings: list[str]) -> dict:
    """A refusal. It is never cached and never counted as a cache miss."""
    return {"answer": message, "mode": "blocked", "cache_hit": False, "similarity": None,
            "matched_question": None, "standalone_question": None, "sources": [], "warnings": warnings,
            "guardrail": {"stage": stage, "rules": rules}}


def _standalone(question: str, history: list[dict] | None, warnings: list[str]) -> tuple[str, bool]:
    """Resolve follow-ups using the chat history. Returns (question_to_use, cache_is_safe).

    The cache is keyed by the standalone question: a bare "and for the cohort?" means different
    things in different chats, so if we cannot resolve it we must not read or write the cache.
    """
    if not history or not _looks_like_followup(question):
        return question, True
    try:
        rewritten = llm_service.rewrite(question, history)
    except Exception as e:
        warnings.append(f"Could not use the chat history for this question ({_msg(e)}); "
                        "answering it on its own.")
        return question, False
    if input_guard.check_input(rewritten).blocked:  # the rewrite must pass the input guard too
        warnings.append("The follow-up could not be resolved safely; answering it on its own.")
        return question, False
    return rewritten, True


@tracing.traced("ask", "chain")
def ask(user_id: str, question: str, history: list[dict] | None = None) -> dict:
    result = _ask(user_id, question, history)
    tracing.annotate(result, user_id)
    return result


def _ask(user_id: str, question: str, history: list[dict] | None) -> dict:
    warnings: list[str] = []

    # 0. input guardrail
    verdict = input_guard.check_input(question, user_id)
    if verdict.blocked:
        return _blocked("input", verdict.message, verdict.rules, warnings)
    warnings += verdict.notes
    question = verdict.text  # sensitive data already masked

    original = question
    question, use_cache = _standalone(question, history, warnings)
    standalone = question if question != original else None
    vec = None

    # 1. semantic cache (any failure here just means "skip the cache")
    if use_cache:
        try:
            vec = embedding_service.embed_question(question)
            hit = redis_cache.lookup(user_id, vec)
            if hit:
                out = output_guard.check_output(hit["answer"], user_id)  # rules may be newer than the entry
                if not out.blocked:
                    redis_cache.record(user_id, True)
                    return {"answer": out.text, "mode": "cache", "cache_hit": True,
                            "similarity": hit["similarity"], "matched_question": hit["question"],
                            "standalone_question": standalone, "sources": hit["sources"],
                            "warnings": warnings + out.notes}
        except Exception as e:
            vec = None
            warnings.append(f"Cache unavailable, continuing without it: {_msg(e)}")

    # 2. miss -> document retrieval, then drop passages that try to give the AI instructions
    chunks, retrieval_ok = [], True
    try:
        chunks = qdrant_service.search(user_id, question)
        chunks, notes = input_guard.filter_chunks(chunks, user_id)
        warnings += notes
    except Exception as e:
        retrieval_ok = False
        warnings.append(f"Document retrieval was unavailable: {_msg(e)}")

    # 3. Gemini (raises ServiceError if Gemini itself is down; the route reports it)
    try:
        answer = llm_service.answer(question, chunks or None)
    except ContentBlocked:
        log_event(user_id, "gemini_safety", ["safety_filter"])
        return _blocked("gemini_safety", SAFETY_FILTER_MESSAGE, ["safety_filter"], warnings)

    # 4. output guardrail
    out: Verdict = output_guard.check_output(answer, user_id)
    if out.blocked:
        return _blocked("output", out.message, out.rules, warnings)
    answer = out.text
    warnings += out.notes

    if not retrieval_ok:
        mode = "general_no_docs"
        answer = ("⚠️ Document retrieval was unavailable, so this answer does NOT use your "
                  "documents.\n\n" + answer)
    else:
        mode = "rag" if chunks else "general"
    sources = _source_view(chunks)

    # 5. count the miss and save the answer (the degraded no-docs answer is never cached)
    try:
        redis_cache.record(user_id, False)
        if vec is not None and retrieval_ok:
            redis_cache.store(user_id, question, vec, answer, sources)
    except Exception as e:
        warnings.append(f"Could not save to cache: {_msg(e)}")

    return {"answer": answer, "mode": mode, "cache_hit": False, "similarity": None,
            "matched_question": None, "standalone_question": standalone,
            "sources": sources, "warnings": warnings}
