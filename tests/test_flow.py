"""End-to-end API tests with the cloud services replaced by fakes (no keys needed).
Run from semantic-rag/:  python -m pytest tests -q
"""
import math
import re

import pytest
from fastapi.testclient import TestClient

from backend.config import settings
from backend.document_processor.extractors import chunk_text
from backend.errors import ServiceError
from backend.main import app
from backend.services import embedding_service, llm_service, qdrant_service, redis_cache


def fake_embed(text):
    v = [0.0] * 384
    for w in re.findall(r"\w+", text.lower()):
        v[hash(w) % 384] += 1
    n = math.sqrt(sum(x * x for x in v)) or 1
    return [x / n for x in v]


class FakeQdrant:
    def __init__(self):
        self.points, self.down = [], False

    def index_chunks(self, user_id, filename, chunks):
        if self.down:
            raise ServiceError("Qdrant is unavailable right now.")
        doc_id = f"d{len(self.points)}"
        self.points += [dict(user_id=user_id, doc_id=doc_id, filename=filename, chunk_index=i, text=t)
                        for i, t in enumerate(chunks)]
        return doc_id

    def search(self, user_id, question, **_):
        if self.down:
            raise ServiceError("Qdrant is unavailable right now.")
        q = set(re.findall(r"\w+", question.lower()))
        return [dict(p, score=0.9) for p in self.points
                if p["user_id"] == user_id and q & set(re.findall(r"\w+", p["text"].lower()))][:4]

    def list_documents(self, user_id):
        return [{"doc_id": p["doc_id"], "filename": p["filename"], "chunks": 1}
                for p in self.points if p["user_id"] == user_id]

    def delete_document(self, user_id, doc_id):
        self.points = [p for p in self.points if not (p["user_id"] == user_id and p["doc_id"] == doc_id)]


@pytest.fixture
def env(monkeypatch):
    fq = FakeQdrant()
    calls = {"llm": 0, "ctx": [], "rewrite": [], "rewrite_fail": False, "asked": []}

    def fake_llm(question, context):
        calls["llm"] += 1
        calls["ctx"].append(context)
        calls["asked"].append(question)
        return "ANSWER"

    def fake_rewrite(question, history):
        calls["rewrite"].append((question, history))
        if calls["rewrite_fail"]:
            raise ServiceError("Gemini is unavailable right now.")
        return f"{history[0]['text']} {question}"  # e.g. "capital of France? and Italy?"

    monkeypatch.setattr(llm_service, "rewrite", fake_rewrite)

    monkeypatch.setattr(redis_cache, "_client", redis_cache.MemoryRedis())
    monkeypatch.setattr(settings, "require_documents", False)  # most tests chat without a file; test_require_documents.py turns it on
    monkeypatch.setattr(embedding_service, "embed_question", fake_embed)
    monkeypatch.setattr(llm_service, "answer", fake_llm)
    for name in ("index_chunks", "search", "list_documents", "delete_document"):
        monkeypatch.setattr(qdrant_service, name, getattr(fq, name))
    return TestClient(app), fq, calls


def signup(client, name):
    r = client.post("/auth/register", json={"username": name, "password": "secret1"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def upload(client, h, text="Paris is the capital of France."):
    return client.post("/documents/upload", headers=h, files={"file": ("a.txt", text.encode())})


def test_auth(env):
    client, _, _ = env
    signup(client, "alice")
    assert client.post("/auth/register", json={"username": "alice", "password": "secret1"}).status_code == 409
    assert client.post("/auth/login", json={"username": "alice", "password": "bad"}).status_code == 401
    assert client.post("/auth/login", json={"username": "alice", "password": "secret1"}).status_code == 200
    assert client.post("/ask", json={"question": "hi"}).status_code == 401


def test_rag_then_cache_hit_with_sources_and_stats(env):
    client, _, calls = env
    h = signup(client, "alice")
    assert upload(client, h).json()["chunks"] == 1
    r1 = client.post("/ask", headers=h, json={"question": "What is the capital of France?"}).json()
    assert r1["mode"] == "rag" and not r1["cache_hit"] and r1["sources"][0]["filename"] == "a.txt"
    r2 = client.post("/ask", headers=h, json={"question": "what is the capital of france"}).json()
    assert r2["cache_hit"] and r2["mode"] == "cache" and r2["sources"] == r1["sources"]
    assert calls["llm"] == 1  # second answer never called Gemini
    s = client.get("/stats", headers=h).json()
    assert (s["hits"], s["misses"], s["hit_rate"]) == (1, 1, 0.5)


def test_user_isolation(env):
    client, _, _ = env
    a, b = signup(client, "alice"), signup(client, "bob")
    upload(client, a)
    assert client.get("/documents", headers=b).json()["documents"] == []
    # bob cannot see alice's documents, even for a question her documents answer
    client.post("/ask", headers=a, json={"question": "capital of France?"})
    r = client.post("/ask", headers=b, json={"question": "capital of France?"}).json()
    assert r["mode"] == "general" and r["sources"] == [] and r["cache_hit"] is False  # nor her cache


def test_qdrant_down_falls_back_and_is_not_cached(env):
    client, fq, _ = env
    h = signup(client, "alice")
    fq.down = True
    r = client.post("/ask", headers=h, json={"question": "capital of France?"}).json()
    assert r["mode"] == "general_no_docs" and "unavailable" in r["warnings"][0]
    assert r["answer"].startswith("⚠️")
    fq.down = False
    assert client.post("/ask", headers=h, json={"question": "capital of France?"}).json()["cache_hit"] is False


def test_redis_down_continues_to_qdrant(env, monkeypatch):
    client, _, _ = env
    h = signup(client, "alice")
    upload(client, h)

    def boom(*a, **k):
        raise RuntimeError("redis down")

    monkeypatch.setattr(redis_cache, "lookup", boom)
    monkeypatch.setattr(redis_cache, "record", boom)
    r = client.post("/ask", headers=h, json={"question": "capital of France?"}).json()
    assert r["mode"] == "rag" and any("Cache unavailable" in w for w in r["warnings"])


def test_gemini_limit_is_reported(env, monkeypatch):
    client, _, _ = env
    h = signup(client, "alice")

    def limited(*a, **k):
        raise ServiceError("Gemini free-tier limit reached. Please wait a minute and try again.", 429)

    monkeypatch.setattr(llm_service, "answer", limited)
    r = client.post("/ask", headers=h, json={"question": "hello"})
    assert r.status_code == 429 and "free-tier" in r.json()["detail"]


def test_upload_changes_clear_cache_and_validation(env):
    client, _, _ = env
    h = signup(client, "alice")
    client.post("/ask", headers=h, json={"question": "capital of France?"})
    assert client.get("/stats", headers=h).json()["cached_entries"] == 1
    upload(client, h)
    assert client.get("/stats", headers=h).json()["cached_entries"] == 0
    bad = client.post("/documents/upload", headers=h, files={"file": ("a.exe", b"x")})
    assert bad.status_code == 400
    empty = client.post("/documents/upload", headers=h, files={"file": ("a.txt", b"   ")})
    assert empty.status_code == 400


def test_chunking():
    chunks = chunk_text("word " * 1000)
    assert len(chunks) > 1 and all(len(c) <= 1000 for c in chunks)
    assert chunk_text("short") == ["short"]


def test_health_without_keys(env):
    client, _, _ = env
    assert client.get("/health").json()["status"] == "ok"


def test_ui_is_served_and_does_not_shadow_api(env):
    client, _, _ = env
    page = client.get("/")
    assert page.status_code == 200 and "Semantic RAG" in page.text
    assert client.get("/app.js").status_code == 200 and client.get("/style.css").status_code == 200
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/documents").status_code == 401  # API route, not a static 404


# ───────────── saved chats + memory ─────────────
def new_chat(client, h):
    return client.post("/chats", headers=h).json()["id"]


def chat_ask(client, h, cid, q):
    r = client.post(f"/chats/{cid}/ask", headers=h, json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


def test_chat_is_saved_and_can_be_reopened(env):
    client, _, _ = env
    h = signup(client, "alice")
    upload(client, h)
    cid = new_chat(client, h)
    r = chat_ask(client, h, cid, "What is the capital of France?")
    assert r["chat"]["title"] == "What is the capital of France?" and r["chat"]["count"] == 2
    saved = client.get(f"/chats/{cid}", headers=h).json()["messages"]
    assert [m["role"] for m in saved] == ["user", "bot"]
    assert saved[1]["mode"] == "rag" and saved[1]["sources"][0]["filename"] == "a.txt"
    assert client.get("/chats", headers=h).json()["chats"][0]["id"] == cid


def test_followup_uses_chat_history_and_first_message_does_not(env):
    client, _, calls = env
    h = signup(client, "alice")
    cid = new_chat(client, h)
    chat_ask(client, h, cid, "capital of France?")
    assert calls["rewrite"] == []  # nothing to remember yet
    r = chat_ask(client, h, cid, "and Italy?")
    question, history = calls["rewrite"][0]
    assert question == "and Italy?" and history[0] == {"role": "user", "text": "capital of France?"}
    assert r["standalone_question"] == "capital of France? and Italy?"
    assert calls["asked"][-1] == "capital of France? and Italy?"  # Gemini got the resolved question
    # a brand-new chat has no memory of the other one
    other = new_chat(client, h)
    chat_ask(client, h, other, "and Italy?")
    assert len(calls["rewrite"]) == 1


def test_long_questions_skip_the_rewrite(env):
    client, _, calls = env
    h = signup(client, "alice")
    cid = new_chat(client, h)
    chat_ask(client, h, cid, "hello")
    chat_ask(client, h, cid, " ".join(["word"] * 15))
    assert calls["rewrite"] == []


def test_unresolved_followup_never_touches_the_cache(env):
    client, _, calls = env
    h = signup(client, "alice")
    cid = new_chat(client, h)
    chat_ask(client, h, cid, "capital of France?")
    before = client.get("/stats", headers=h).json()["cached_entries"]
    calls["rewrite_fail"] = True
    r = chat_ask(client, h, cid, "and Italy?")
    assert any("chat history" in w for w in r["warnings"]) and r["cache_hit"] is False
    assert client.get("/stats", headers=h).json()["cached_entries"] == before  # nothing ambiguous stored


def test_chats_are_private_and_deletable(env):
    client, _, _ = env
    a, b = signup(client, "alice"), signup(client, "bob")
    cid = new_chat(client, a)
    chat_ask(client, a, cid, "capital of France?")
    assert client.get(f"/chats/{cid}", headers=b).status_code == 404
    assert client.post(f"/chats/{cid}/ask", headers=b, json={"question": "hi"}).status_code == 404
    assert client.get("/chats", headers=b).json()["chats"] == []
    assert client.delete(f"/chats/{cid}", headers=b).status_code == 200  # no-op for bob
    assert client.get(f"/chats/{cid}", headers=a).status_code == 200      # alice's chat still there
    client.delete(f"/chats/{cid}", headers=a)
    assert client.get(f"/chats/{cid}", headers=a).status_code == 404
    assert client.get("/chats").status_code == 401
    assert client.get("/chats/not-a-valid-id", headers=a).status_code == 422


def test_failed_answer_is_not_saved(env, monkeypatch):
    client, _, _ = env
    h = signup(client, "alice")
    cid = new_chat(client, h)

    def down(*a, **k):
        raise ServiceError("Gemini free-tier limit reached. Please wait a minute and try again.", 429)

    monkeypatch.setattr(llm_service, "answer", down)
    assert client.post(f"/chats/{cid}/ask", headers=h, json={"question": "hi"}).status_code == 429
    assert client.get(f"/chats/{cid}", headers=h).json()["messages"] == []
