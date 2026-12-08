"""Document storage and search in Qdrant Cloud. Embeddings are made by Qdrant Cloud Inference.
Every point carries user_id, and every query filters on it -> per-user data isolation.
"""
import uuid

from qdrant_client import QdrantClient, models

from backend import tracing
from backend.config import settings
from backend.errors import ServiceError, friendly

_client = None
_ready = False
BATCH = 32
MAX_CHUNKS_PER_FILE = 400  # keeps one upload inside free-tier inference limits


def _get() -> QdrantClient:
    global _client
    if not settings.qdrant_url or not settings.qdrant_api_key:
        raise ServiceError("Qdrant is not configured (QDRANT_URL / QDRANT_API_KEY).", 503)
    if _client is None:
        _client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key,
                               cloud_inference=True, timeout=30)
    return _client


def _ensure_collection(c: QdrantClient) -> None:
    global _ready
    if _ready:
        return
    name = settings.qdrant_collection
    if not c.collection_exists(name):
        c.create_collection(name, vectors_config=models.VectorParams(
            size=settings.embed_dim, distance=models.Distance.COSINE))
    for field in ("user_id", "doc_id"):  # Qdrant Cloud needs indexes to filter on a field
        c.create_payload_index(name, field, models.PayloadSchemaType.KEYWORD)
    _ready = True


def _doc(text: str) -> models.Document:
    return models.Document(text=text, model=settings.qdrant_embed_model)


def _user_filter(user_id: str, doc_id: str | None = None) -> models.Filter:
    must = [models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id))]
    if doc_id:
        must.append(models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id)))
    return models.Filter(must=must)


def index_chunks(user_id: str, filename: str, chunks: list[str]) -> str:
    if len(chunks) > MAX_CHUNKS_PER_FILE:
        raise ServiceError(f"File is too large for the free tier (max {MAX_CHUNKS_PER_FILE} chunks).", 400)
    doc_id = uuid.uuid4().hex
    try:
        c = _get()
        _ensure_collection(c)
        for i in range(0, len(chunks), BATCH):
            points = [
                models.PointStruct(
                    id=str(uuid.uuid4()), vector=_doc(text),
                    payload={"user_id": user_id, "doc_id": doc_id, "filename": filename,
                             "chunk_index": i + j, "text": text})
                for j, text in enumerate(chunks[i:i + BATCH])
            ]
            c.upsert(settings.qdrant_collection, points=points)
    except ServiceError:
        raise
    except Exception as e:
        raise friendly("Qdrant", e)
    return doc_id


@tracing.traced("qdrant_search", "retriever")
def search(user_id: str, question: str, limit: int = 4, min_score: float = 0.35) -> list[dict]:
    try:
        c = _get()
        _ensure_collection(c)
        res = c.query_points(settings.qdrant_collection, query=_doc(question),
                             query_filter=_user_filter(user_id), limit=limit,
                             score_threshold=min_score, with_payload=True)
    except ServiceError:
        raise
    except Exception as e:
        raise friendly("Qdrant", e)
    return [{"filename": p.payload["filename"], "chunk_index": p.payload["chunk_index"],
             "text": p.payload["text"], "score": round(p.score, 3)} for p in res.points]


def list_documents(user_id: str) -> list[dict]:
    try:
        c = _get()
        _ensure_collection(c)
        docs, offset = {}, None
        while True:
            points, offset = c.scroll(settings.qdrant_collection, scroll_filter=_user_filter(user_id),
                                      limit=256, offset=offset, with_payload=["doc_id", "filename"])
            for p in points:
                d = docs.setdefault(p.payload["doc_id"], {"doc_id": p.payload["doc_id"],
                                                          "filename": p.payload["filename"], "chunks": 0})
                d["chunks"] += 1
            if offset is None:
                break
    except ServiceError:
        raise
    except Exception as e:
        raise friendly("Qdrant", e)
    return sorted(docs.values(), key=lambda d: d["filename"])


def delete_document(user_id: str, doc_id: str) -> None:
    try:
        c = _get()
        _ensure_collection(c)
        c.delete(settings.qdrant_collection,
                 points_selector=models.FilterSelector(filter=_user_filter(user_id, doc_id)))
    except ServiceError:
        raise
    except Exception as e:
        raise friendly("Qdrant", e)
