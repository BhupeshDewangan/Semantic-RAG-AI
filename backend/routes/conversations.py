"""Saved chats: list, create, open, delete, ask inside a chat (which remembers earlier messages),
and edit or delete individual messages."""
import time
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel

from backend.errors import ServiceError, friendly
from backend.routes.auth import current_user
from backend.services import chat_store, doc_registry, rag_service

router = APIRouter(prefix="/chats", tags=["chats"])
ChatId = Path(pattern=r"^[a-f0-9]{12}$")
MsgId = Path(pattern=r"^[a-f0-9]{10}$")
HISTORY_MESSAGES = 6   # how many recent messages are used to understand a follow-up


class Question(BaseModel):
    question: str


@contextmanager
def _redis():
    """Turn any Redis failure into a short user-facing error."""
    try:
        yield
    except (ServiceError, HTTPException):
        raise
    except Exception as e:
        raise friendly("Redis", e)


def _messages_or_404(user_id: str, chat_id: str) -> list[dict]:
    with _redis():
        messages = chat_store.get_messages(user_id, chat_id)
    if messages is None:
        raise HTTPException(404, "Chat not found.")
    return messages


def _clean_question(q: Question) -> str:
    text = q.question.strip()
    if not text:
        raise HTTPException(400, "Please type a question.")
    if len(text) > 1000:
        raise HTTPException(400, "Question is too long (max 1000 characters).")
    return text


def _answer_and_save(user_id: str, chat_id: str, text: str, kept: list[dict]) -> dict:
    """Answer `text` knowing only the earlier messages `kept`, then save kept + the new exchange.
    If answering fails nothing is saved, so the chat stays exactly as it was."""
    doc_registry.require_documents(user_id)
    # blocked exchanges are kept for display but never fed back to Gemini (history poisoning)
    history = [{"role": "user" if m["role"] == "user" else "assistant", "text": m["answer"][:400]}
               for m in kept[-HISTORY_MESSAGES:] if not m.get("blocked") and m.get("mode") != "blocked"]
    result = rag_service.ask(user_id, text, history)

    now = time.time()
    user_msg, bot_msg = chat_store.new_id(), chat_store.new_id()
    new = [{"id": user_msg, "role": "user", "answer": text, "ts": now, "blocked": result["mode"] == "blocked"},
           {"id": bot_msg, "role": "bot", **result, "ts": now}]
    result["ids"] = {"user": user_msg, "bot": bot_msg}
    try:  # the answer is already computed; failing to save it should not lose it
        result["chat"] = chat_store.set_messages(user_id, chat_id, kept + new)
    except Exception as e:
        result["warnings"].append(f"This message could not be saved to your chat history: "
                                  f"{getattr(e, 'message', e)}")
    return result


@router.get("")
def list_chats(user_id: str = Depends(current_user)):
    with _redis():
        return {"chats": chat_store.list_chats(user_id)}


@router.post("")
def create_chat(user_id: str = Depends(current_user)):
    doc_registry.require_documents(user_id)  # no chats until a document is uploaded
    with _redis():
        return chat_store.create_chat(user_id)


@router.get("/{chat_id}")
def get_chat(chat_id: str = ChatId, user_id: str = Depends(current_user)):
    return {"id": chat_id, "messages": _messages_or_404(user_id, chat_id)}


@router.delete("/{chat_id}")
def delete_chat(chat_id: str = ChatId, user_id: str = Depends(current_user)):
    with _redis():
        chat_store.delete_chat(user_id, chat_id)
    return {"deleted": chat_id}


@router.post("/{chat_id}/ask")
def ask_in_chat(q: Question, chat_id: str = ChatId, user_id: str = Depends(current_user)):
    text = _clean_question(q)
    return _answer_and_save(user_id, chat_id, text, _messages_or_404(user_id, chat_id))


@router.post("/{chat_id}/messages/{msg_id}/edit")
def edit_message(q: Question, chat_id: str = ChatId, msg_id: str = MsgId, user_id: str = Depends(current_user)):
    """Replace one of your questions. Like ChatGPT, everything after it is removed (those later messages were
    based on the old question) and the new question gets a fresh answer."""
    text = _clean_question(q)
    past = _messages_or_404(user_id, chat_id)
    i = next((n for n, m in enumerate(past) if m["id"] == msg_id), None)
    if i is None:
        raise HTTPException(404, "Message not found.")
    if past[i]["role"] != "user":
        raise HTTPException(400, "Only your own questions can be edited.")
    return _answer_and_save(user_id, chat_id, text, past[:i])


@router.delete("/{chat_id}/messages/{msg_id}")
def delete_message(chat_id: str = ChatId, msg_id: str = MsgId, user_id: str = Depends(current_user)):
    """Delete a question and its answer together."""
    _messages_or_404(user_id, chat_id)
    with _redis():
        done = chat_store.delete_exchange(user_id, chat_id, msg_id)
    if done is None:
        raise HTTPException(404, "Message not found.")
    return {"deleted": done[0], "chat": done[1]}
