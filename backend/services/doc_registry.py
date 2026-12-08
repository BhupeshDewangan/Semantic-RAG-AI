"""Which documents each user has, kept in Redis so "does this user have any document?" is a cheap check
(no Qdrant call on every question). Chatting is only allowed once a user has uploaded a document."""
from backend.config import settings
from backend.errors import ServiceError
from backend.services import qdrant_service, redis_cache

MESSAGE = "Please upload a document first. You can start chatting once at least one document is uploaded."


def _key(user: str) -> str:
    return f"docs:{user}"


def add(user: str, doc_id: str) -> None:
    redis_cache.get_client().sadd(_key(user), doc_id)


def remove(user: str, doc_id: str) -> None:
    redis_cache.get_client().srem(_key(user), doc_id)


def sync(user: str, docs: list[dict]) -> None:
    """Make the registry match what Qdrant actually holds (heals any drift)."""
    r = redis_cache.get_client()
    r.delete(_key(user))
    if docs:
        r.sadd(_key(user), *[d["doc_id"] for d in docs])


def has_documents(user: str) -> bool:
    if (redis_cache.get_client().scard(_key(user)) or 0) > 0:
        return True
    docs = qdrant_service.list_documents(user)  # first time, or files uploaded before the registry existed
    if docs:
        sync(user, docs)
    return bool(docs)


def require_documents(user: str) -> None:
    """Raise 409 if the user has no documents. If we cannot find out (Redis or Qdrant down) we do not
    block: the normal fallbacks apply and the user is not locked out by an outage."""
    if not settings.require_documents:
        return
    try:
        ok = has_documents(user)
    except Exception:
        return
    if not ok:
        raise ServiceError(MESSAGE, 409)
