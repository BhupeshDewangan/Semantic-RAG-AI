"""Embeddings for the semantic cache (Gemini free tier, 384 dims to match Qdrant's model).
Document embeddings are done by Qdrant Cloud Inference inside qdrant_service.
"""
import math

from google.genai import types

from backend import tracing
from backend.config import settings
from backend.errors import ServiceError, friendly
from backend.services.gemini_client import get_client

EMBED_MODEL = "gemini-embedding-001"


@tracing.traced("embed_question", "embedding")
def embed_question(text: str) -> list[float]:
    if not settings.gemini_api_key:
        raise ServiceError("GEMINI_API_KEY is not set.", 503)
    try:
        res = get_client().models.embed_content(
            model=EMBED_MODEL,
            contents=text,
            config=types.EmbedContentConfig(
                output_dimensionality=settings.embed_dim, task_type="SEMANTIC_SIMILARITY"
            ),
        )
        vec = res.embeddings[0].values
    except Exception as e:
        raise friendly("Gemini embeddings", e)
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0  # truncated vectors must be re-normalised
    return [round(x / norm, 5) for x in vec]
