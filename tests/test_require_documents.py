"""A user must upload a document before chatting. Everything here uses fakes: no real Gemini, Qdrant or Redis."""
import pytest

from backend.config import settings
from backend.services import doc_registry, qdrant_service
from tests.test_flow import env, signup, upload  # noqa: F401  (env is a fixture)


@pytest.fixture
def strict(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "require_documents", True)
    return env


def assert_needs_document(r):
    assert r.status_code == 409 and "upload a document first" in r.json()["detail"].lower()


def test_a_new_account_cannot_chat_until_it_uploads_a_document(strict):
    client, _, calls = strict
    h = signup(client, "newbie")
    assert_needs_document(client.post("/chats", headers=h))                                  # no new chat
    assert_needs_document(client.post("/ask", headers=h, json={"question": "hello there"}))  # no stateless ask
    assert calls["llm"] == 0                                                                  # Gemini was never reached

    assert upload(client, h).status_code == 200
    cid = client.post("/chats", headers=h).json()["id"]
    r = client.post(f"/chats/{cid}/ask", headers=h, json={"question": "capital of France?"})
    assert r.status_code == 200 and r.json()["mode"] == "rag"


def test_deleting_the_last_document_locks_the_chat_again(strict):
    client, _, _ = strict
    h = signup(client, "alice")
    doc = upload(client, h).json()["doc_id"]
    cid = client.post("/chats", headers=h).json()["id"]
    client.post(f"/chats/{cid}/ask", headers=h, json={"question": "capital of France?"})
    assert client.delete(f"/documents/{doc}", headers=h).status_code == 200
    assert_needs_document(client.post(f"/chats/{cid}/ask", headers=h, json={"question": "and Italy?"}))
    assert_needs_document(client.post("/chats", headers=h))
    mid = client.get(f"/chats/{cid}", headers=h).json()["messages"][0]["id"]
    assert_needs_document(client.post(f"/chats/{cid}/messages/{mid}/edit", headers=h, json={"question": "another one"}))
    assert client.get(f"/chats/{cid}", headers=h).status_code == 200  # old chats can still be read


def test_documents_are_per_user(strict):
    client, _, _ = strict
    a, b = signup(client, "alice"), signup(client, "bob")
    upload(client, a)
    assert client.post("/chats", headers=a).status_code == 200
    assert_needs_document(client.post("/chats", headers=b))  # alice's file does not unlock bob


def test_files_uploaded_before_this_rule_existed_still_count(strict):
    client, fq, _ = strict
    h = signup(client, "veteran")
    fq.index_chunks("veteran", "old.txt", ["an old document"])  # in Qdrant, but never registered in Redis
    assert doc_registry.has_documents("veteran") is True
    assert client.post("/chats", headers=h).status_code == 200
    assert doc_registry._key("veteran")  # and it is now remembered, so Qdrant is not asked every time


def test_an_outage_does_not_lock_users_out(strict, monkeypatch):
    client, _, _ = strict
    h = signup(client, "alice")

    def down(user):
        raise RuntimeError("qdrant is down")

    monkeypatch.setattr(qdrant_service, "list_documents", down)
    assert client.post("/chats", headers=h).status_code == 200  # cannot verify -> do not block


def test_the_rule_can_be_switched_off(env, monkeypatch):  # noqa: F811
    client, _, _ = env
    monkeypatch.setattr(settings, "require_documents", False)
    h = signup(client, "alice")
    assert client.post("/chats", headers=h).status_code == 200


def test_the_ui_is_told_whether_documents_are_required(strict, monkeypatch):
    client, _, _ = strict
    h = signup(client, "alice")
    assert client.get("/auth/me", headers=h).json()["require_documents"] is True
    monkeypatch.setattr(settings, "require_documents", False)
    assert client.get("/auth/me", headers=h).json()["require_documents"] is False
