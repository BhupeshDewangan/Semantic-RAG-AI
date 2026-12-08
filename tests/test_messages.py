"""Edit and delete for individual chat messages."""
import json

from backend.errors import ServiceError
from backend.services import chat_store, llm_service
from tests.test_flow import chat_ask, env, new_chat, signup  # noqa: F401  (env is a fixture)

Q1, Q2, Q3 = "What is the capital of France?", "largest city of Canada by population", "tallest mountain in Asia please"


def saved(client, h, cid):
    return client.get(f"/chats/{cid}", headers=h).json()["messages"]


def chat_with_three_questions(client, h):
    cid = new_chat(client, h)
    for q in (Q1, Q2, Q3):
        chat_ask(client, h, cid, q)
    return cid


def test_every_message_has_a_stable_id_and_ask_returns_them(env):  # noqa: F811
    client, _, _ = env
    h = signup(client, "alice")
    cid = new_chat(client, h)
    r = chat_ask(client, h, cid, Q1)
    messages = saved(client, h, cid)
    assert [m["id"] for m in messages] == [r["ids"]["user"], r["ids"]["bot"]]
    assert [m["id"] for m in saved(client, h, cid)] == [m["id"] for m in messages]


def test_deleting_either_message_removes_the_question_and_its_answer(env):  # noqa: F811
    client, _, _ = env
    h = signup(client, "alice")
    cid = chat_with_three_questions(client, h)
    m = saved(client, h, cid)
    assert len(m) == 6

    r = client.delete(f"/chats/{cid}/messages/{m[2]['id']}", headers=h).json()      # the question of Q2
    assert r["deleted"] == [m[2]["id"], m[3]["id"]] and r["chat"]["count"] == 4
    assert [x["answer"] for x in saved(client, h, cid) if x["role"] == "user"] == [Q1, Q3]

    m = saved(client, h, cid)
    r = client.delete(f"/chats/{cid}/messages/{m[1]['id']}", headers=h).json()      # the ANSWER to Q1
    assert r["deleted"] == [m[0]["id"], m[1]["id"]]
    assert r["chat"]["title"] == Q3[:48]                                            # title follows the first question
    assert client.get("/chats", headers=h).json()["chats"][0]["count"] == 2


def test_editing_replaces_the_question_and_drops_what_came_after(env):  # noqa: F811
    client, _, calls = env
    h = signup(client, "alice")
    cid = new_chat(client, h)
    for q in (Q1, "and Italy?", Q3):
        chat_ask(client, h, cid, q)
    before = saved(client, h, cid)

    r = client.post(f"/chats/{cid}/messages/{before[2]['id']}/edit", headers=h, json={"question": "and Spain?"})
    assert r.status_code == 200
    after = saved(client, h, cid)
    assert [m["answer"] for m in after if m["role"] == "user"] == [Q1, "and Spain?"]   # Q3 is gone
    assert [m["id"] for m in after[:2]] == [m["id"] for m in before[:2]]                # earlier ones untouched
    assert after[2]["id"] == r.json()["ids"]["user"] != before[2]["id"]
    question, history = calls["rewrite"][-1]
    assert question == "and Spain?" and history == [{"role": "user", "text": Q1},
                                                    {"role": "assistant", "text": "ANSWER"}]


def test_editing_the_first_question_renames_the_chat(env):  # noqa: F811
    client, _, _ = env
    h = signup(client, "alice")
    cid = chat_with_three_questions(client, h)
    first = saved(client, h, cid)[0]
    r = client.post(f"/chats/{cid}/messages/{first['id']}/edit", headers=h, json={"question": "Brand new topic here"})
    assert r.json()["chat"]["title"] == "Brand new topic here" and r.json()["chat"]["count"] == 2


def test_a_failed_edit_leaves_the_chat_untouched(env, monkeypatch):  # noqa: F811
    client, _, _ = env
    h = signup(client, "alice")
    cid = chat_with_three_questions(client, h)
    before = saved(client, h, cid)

    def limit(*a, **k):
        raise ServiceError("Gemini free-tier limit reached. Please wait a minute and try again.", 429)

    monkeypatch.setattr(llm_service, "answer", limit)
    r = client.post(f"/chats/{cid}/messages/{before[2]['id']}/edit", headers=h, json={"question": "something new here ok"})
    assert r.status_code == 429
    assert saved(client, h, cid) == before


def test_only_questions_can_be_edited_and_input_is_checked(env):  # noqa: F811
    client, _, _ = env
    h = signup(client, "alice")
    cid = chat_with_three_questions(client, h)
    m = saved(client, h, cid)
    url = lambda i: f"/chats/{cid}/messages/{m[i]['id']}/edit"  # noqa: E731
    assert client.post(url(1), headers=h, json={"question": "new text"}).status_code == 400       # an answer
    assert client.post(url(0), headers=h, json={"question": "   "}).status_code == 400            # empty
    assert client.post(url(0), headers=h, json={"question": "x" * 1001}).status_code == 400       # too long
    assert client.post(f"/chats/{cid}/messages/{'a' * 10}/edit", headers=h, json={"question": "q"}).status_code == 404
    assert client.delete(f"/chats/{cid}/messages/{'a' * 10}", headers=h).status_code == 404
    assert client.delete(f"/chats/{cid}/messages/not-valid", headers=h).status_code == 422
    assert saved(client, h, cid) == m


def test_nobody_else_can_edit_or_delete_your_messages(env):  # noqa: F811
    client, _, _ = env
    a, b = signup(client, "alice"), signup(client, "bob")
    cid = chat_with_three_questions(client, a)
    m = saved(client, a, cid)
    assert client.delete(f"/chats/{cid}/messages/{m[0]['id']}", headers=b).status_code == 404
    assert client.post(f"/chats/{cid}/messages/{m[0]['id']}/edit", headers=b, json={"question": "hijack"}).status_code == 404
    assert client.delete(f"/chats/{cid}/messages/{m[0]['id']}").status_code == 401
    assert saved(client, a, cid) == m


def test_old_chats_without_ids_are_upgraded_once(env):  # noqa: F811
    client, _, _ = env
    h = signup(client, "alice")
    cid = new_chat(client, h)
    legacy = [{"role": "user", "answer": "old question", "ts": 1},
              {"role": "bot", "answer": "old answer", "mode": "general", "ts": 1, "sources": [], "warnings": []}]
    chat_store._r().set(chat_store._key("alice", cid), json.dumps({"messages": legacy}))
    first = saved(client, h, cid)
    assert all(m["id"] for m in first)
    assert [m["id"] for m in saved(client, h, cid)] == [m["id"] for m in first]  # the ids were saved
    assert client.delete(f"/chats/{cid}/messages/{first[0]['id']}", headers=h).json()["chat"]["count"] == 0
