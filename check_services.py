"""Step 1 test: confirms each cloud service is reachable with your keys.
Run from semantic-rag/:  python check_services.py
"""
import sys
from backend.config import settings


def check_qdrant():
    from qdrant_client import QdrantClient
    c = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=15)
    return f"{len(c.get_collections().collections)} collections"


def check_redis():
    from upstash_redis import Redis
    r = Redis(url=settings.upstash_redis_rest_url, token=settings.upstash_redis_rest_token)
    return f"PING -> {r.ping()}"


def check_gemini():
    from google import genai
    c = genai.Client(api_key=settings.gemini_api_key)
    out = c.models.generate_content(model=settings.gemini_model, contents="Reply with the word: ok")
    return out.text.strip()


failed = False
for name, fn in [("Qdrant", check_qdrant), ("Upstash Redis", check_redis), ("Gemini", check_gemini)]:
    try:
        print(f"[OK]   {name}: {fn()}")
    except Exception as e:
        failed = True
        print(f"[FAIL] {name}: {type(e).__name__}: {str(e)[:150]}")
sys.exit(1 if failed else 0)
