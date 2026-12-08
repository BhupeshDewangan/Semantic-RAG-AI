"""Semantic cache + stats + user store on Upstash Redis.

Upstash Redis cannot search vectors, so each user's cached questions live in one hash
(field = id, value = JSON with the question vector) and we compare by cosine similarity
in Python. The cache is capped per user, which keeps this fast and inside free limits.
If Upstash is not configured we fall back to an in-memory store (dev only, lost on restart).
"""
import json
import time
import uuid

from backend import tracing
from backend.config import settings

MAX_ENTRIES_PER_USER = 50


class MemoryRedis:
    """Tiny stand-in for the Redis calls we use."""

    def __init__(self):
        self.kv, self.hashes, self.sets = {}, {}, {}

    def get(self, k):
        return self.kv.get(k)

    def set(self, k, v, ex=None):
        self.kv[k] = v

    def incr(self, k):
        self.kv[k] = int(self.kv.get(k, 0)) + 1
        return self.kv[k]

    def delete(self, *ks):
        for k in ks:
            self.kv.pop(k, None)
            self.hashes.pop(k, None)
            self.sets.pop(k, None)

    def hset(self, k, field=None, value=None):
        self.hashes.setdefault(k, {})[field] = value

    def sadd(self, k, *members):
        self.sets.setdefault(k, set()).update(members)

    def srem(self, k, *members):
        self.sets.get(k, set()).difference_update(members)

    def scard(self, k):
        return len(self.sets.get(k, set()))

    def hget(self, k, field):
        return self.hashes.get(k, {}).get(field)

    def hgetall(self, k):
        return dict(self.hashes.get(k, {}))

    def hdel(self, k, *fields):
        for f in fields:
            self.hashes.get(k, {}).pop(f, None)


_client = None


def get_client():
    global _client
    if _client is None:
        if settings.upstash_redis_rest_url and settings.upstash_redis_rest_token:
            from upstash_redis import Redis
            _client = Redis(url=settings.upstash_redis_rest_url, token=settings.upstash_redis_rest_token)
        else:
            _client = MemoryRedis()
    return _client


def is_persistent() -> bool:
    return not isinstance(get_client(), MemoryRedis)


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))  # vectors are already normalised


def _entries(user_id: str) -> dict:
    return get_client().hgetall(f"cache:{user_id}") or {}


@tracing.traced("cache_lookup", "tool")
def lookup(user_id: str, vec: list[float]) -> dict | None:
    """Return the best cached entry at or above the similarity threshold, else None."""
    best, best_score = None, 0.0
    for raw in _entries(user_id).values():
        entry = json.loads(raw)
        score = _cos(vec, entry["vec"])
        if score > best_score:
            best, best_score = entry, score
    if best and best_score >= settings.cache_similarity_threshold:
        return {"answer": best["answer"], "sources": best["sources"],
                "question": best["question"], "similarity": round(best_score, 3)}
    return None


def store(user_id: str, question: str, vec: list[float], answer: str, sources: list[dict]) -> None:
    r, key = get_client(), f"cache:{user_id}"
    entries = _entries(user_id)
    if len(entries) >= MAX_ENTRIES_PER_USER:  # evict the oldest entry
        oldest = min(entries, key=lambda f: json.loads(entries[f])["ts"])
        r.hdel(key, oldest)
    entry = {"question": question, "vec": vec, "answer": answer, "sources": sources, "ts": time.time()}
    r.hset(key, str(uuid.uuid4()), json.dumps(entry))


def clear(user_id: str) -> None:
    """Called when documents change, because cached answers may now be stale."""
    get_client().delete(f"cache:{user_id}")


def record(user_id: str, hit: bool) -> None:
    get_client().incr(f"stats:{user_id}:{'hits' if hit else 'misses'}")


def stats(user_id: str) -> dict:
    r = get_client()
    hits = int(r.get(f"stats:{user_id}:hits") or 0)
    misses = int(r.get(f"stats:{user_id}:misses") or 0)
    total = hits + misses
    return {"hits": hits, "misses": misses, "total": total,
            "hit_rate": round(hits / total, 3) if total else 0.0,
            "cached_entries": len(_entries(user_id))}


# --- user accounts (same store, so no extra database is needed) ---
def get_user(username: str) -> dict | None:
    raw = get_client().get(f"user:{username}")
    return json.loads(raw) if raw else None


def save_user(username: str, data: dict) -> None:
    get_client().set(f"user:{username}", json.dumps(data))
