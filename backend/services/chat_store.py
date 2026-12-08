"""Saved conversations, kept in Upstash Redis so they survive refreshes and work from any device.

chats:{user}        hash   chat_id -> JSON meta {id, title, created, updated, count}
chat:{user}:{id}    string JSON {"messages": [...]}   (every message has a stable "id")

The user id is part of every key, so one user can never read another user's chats.
"""
import json
import time
import uuid

from backend.services import redis_cache

MAX_CHATS = 30       # per user; the least recently used chats are removed first
MAX_MESSAGES = 60    # per chat; keeps each record small for Upstash's free request size limit


def _r():
    return redis_cache.get_client()


def _idx(user: str) -> str:
    return f"chats:{user}"


def _key(user: str, chat_id: str) -> str:
    return f"chat:{user}:{chat_id}"


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def list_chats(user: str) -> list[dict]:
    metas = [json.loads(v) for v in (_r().hgetall(_idx(user)) or {}).values()]
    return sorted(metas, key=lambda m: -m["updated"])


def create_chat(user: str) -> dict:
    now = time.time()
    meta = {"id": uuid.uuid4().hex[:12], "title": "New chat", "created": now, "updated": now, "count": 0}
    _r().set(_key(user, meta["id"]), json.dumps({"messages": []}))
    _r().hset(_idx(user), meta["id"], json.dumps(meta))
    for old in list_chats(user)[MAX_CHATS:]:
        delete_chat(user, old["id"])
    return meta


def get_messages(user: str, chat_id: str) -> list[dict] | None:
    """None means the chat does not exist (or belongs to someone else).
    Messages saved before ids existed get one here, and it is saved so it stays the same."""
    raw = _r().get(_key(user, chat_id))
    if not raw:
        return None
    messages = json.loads(raw)["messages"]
    missing = [m for m in messages if not m.get("id")]
    for m in missing:
        m["id"] = new_id()
    if missing:
        try:
            _r().set(_key(user, chat_id), json.dumps({"messages": messages}))
        except Exception:  # ids are regenerated on the next read; nothing is lost
            pass
    return messages


def set_messages(user: str, chat_id: str, messages: list[dict]) -> dict:
    """Replace a chat's messages and refresh its title, count and time. Returns the chat's meta."""
    messages = messages[-MAX_MESSAGES:]
    first_q = next((m["answer"] for m in messages if m["role"] == "user"), "")
    raw = _r().hget(_idx(user), chat_id)
    now = time.time()
    meta = {"id": chat_id, "title": first_q.strip()[:48] or "New chat", "updated": now,
            "count": len(messages), "created": json.loads(raw)["created"] if raw else now}
    _r().set(_key(user, chat_id), json.dumps({"messages": messages}))
    _r().hset(_idx(user), chat_id, json.dumps(meta))
    return meta


def append(user: str, chat_id: str, new: list[dict]) -> dict:
    return set_messages(user, chat_id, (get_messages(user, chat_id) or []) + new)


def delete_exchange(user: str, chat_id: str, msg_id: str) -> tuple[list[str], dict] | None:
    """Delete a question together with its answer (an answer alone, or a question alone, makes no sense).
    Works from either message. Returns (deleted_ids, chat_meta), or None if the message does not exist."""
    messages = get_messages(user, chat_id) or []
    i = next((n for n, m in enumerate(messages) if m["id"] == msg_id), None)
    if i is None:
        return None
    if messages[i]["role"] == "user":
        pair = [i] + ([i + 1] if i + 1 < len(messages) and messages[i + 1]["role"] == "bot" else [])
    else:
        pair = ([i - 1] if i > 0 and messages[i - 1]["role"] == "user" else []) + [i]
    deleted = [messages[n]["id"] for n in pair]
    meta = set_messages(user, chat_id, [m for n, m in enumerate(messages) if n not in pair])
    return deleted, meta


def delete_chat(user: str, chat_id: str) -> None:
    _r().delete(_key(user, chat_id))
    _r().hdel(_idx(user), chat_id)
