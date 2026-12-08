"""One shared Gemini client, so we reuse the HTTPS connection instead of reconnecting on every call."""
from functools import lru_cache

from google import genai
from google.genai import types

from backend.config import settings


@lru_cache(maxsize=1)
def get_client() -> genai.Client:
    return genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=45000))
