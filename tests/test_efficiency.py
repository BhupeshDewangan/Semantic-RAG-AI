"""Tests for the cost/latency savers: skip the follow-up rewrite when it is not needed, and limit Gemini thinking."""
from types import SimpleNamespace

import pytest

from backend.config import settings
from backend.services import llm_service
from backend.services.rag_service import _looks_like_followup
from tests.test_flow import chat_ask, env, new_chat, signup  # noqa: F401  (env is a fixture)

FOLLOWUPS = ["and Italy?", "and how many hospitals?", "What about the second one?", "why?", "how many are there",
             "Is it free for staff?", "what is their deadline", "aur uska kya hoga", "और इसका क्या?", "tell me more about that"]
STANDALONE = ["What is the capital of France?", "what is the capital of france",
              "How many hospitals does Project Falcon cover?", "Summarise the pilot plan for March",
              " ".join(["word"] * 15)]


@pytest.mark.parametrize("q", FOLLOWUPS)
def test_followups_are_detected(q):
    assert _looks_like_followup(q)


@pytest.mark.parametrize("q", STANDALONE)
def test_standalone_questions_are_left_alone(q):
    assert not _looks_like_followup(q)


def test_standalone_question_in_a_chat_skips_the_rewrite_and_uses_the_cache(env):  # noqa: F811
    client, _, calls = env
    h = signup(client, "alice")
    chat_ask(client, h, new_chat(client, h), "What is the capital of France?")
    cid = new_chat(client, h)
    chat_ask(client, h, cid, "tell me a fact")                                   # gives the chat some history
    r = chat_ask(client, h, cid, "what is the capital of france")                # a full question: no rewrite
    assert calls["rewrite"] == [] and r["cache_hit"] is True and r["standalone_question"] is None


class FakeGemini:
    def __init__(self, fail_on_thinking=False):
        self.configs, self.prompts, self.fail_on_thinking = [], [], fail_on_thinking
        self.models = SimpleNamespace(generate_content=self._call)

    def _call(self, model, contents, config):
        self.configs.append(config)
        self.prompts.append(contents)
        if self.fail_on_thinking and config.thinking_config is not None:
            raise ValueError("400 INVALID_ARGUMENT: thinking_level is not supported by this model")
        return SimpleNamespace(usage_metadata=None, candidates=[], prompt_feedback=None, text="fine")


def test_thinking_level_is_sent_to_gemini(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(llm_service, "get_client", lambda: fake)
    monkeypatch.setattr(settings, "gemini_thinking_level", "minimal")
    assert llm_service._generate("p", "s") == "fine"
    assert str(fake.configs[0].thinking_config.thinking_level).lower().endswith("minimal")
    monkeypatch.setattr(settings, "gemini_thinking_level", "")
    llm_service._generate("p", "s")
    assert fake.configs[1].thinking_config is None  # empty setting = the model's own default


def test_models_without_thinking_support_still_work(monkeypatch):
    fake = FakeGemini(fail_on_thinking=True)
    monkeypatch.setattr(llm_service, "get_client", lambda: fake)
    monkeypatch.setattr(settings, "gemini_thinking_level", "minimal")
    assert llm_service._generate("p", "s") == "fine"
    assert len(fake.configs) == 2 and fake.configs[1].thinking_config is None


def test_without_documents_gemini_is_asked_for_a_general_answer(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(llm_service, "get_client", lambda: fake)
    llm_service.answer("tallest mountain in Asia?", None)
    assert "general knowledge" in fake.prompts[-1] and "No documents are available" not in fake.prompts[-1]
    assert "general knowledge" in llm_service.SYSTEM  # the rules must not forbid it either
    llm_service.answer("how many hospitals?", [{"filename": "f.txt", "chunk_index": 0, "score": 1, "text": "12 hospitals"}])
    assert "<documents>" in fake.prompts[-1] and "12 hospitals" in fake.prompts[-1]
