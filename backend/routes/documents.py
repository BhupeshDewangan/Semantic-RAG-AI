from fastapi import APIRouter, Depends, UploadFile

from backend.config import settings
from backend.document_processor.extractors import chunk_text, extract_text
from backend.errors import ServiceError
from backend.guardrails import input_guard, pii
from backend.guardrails.common import mode
from backend.routes.auth import current_user
from backend.services import doc_registry, qdrant_service, redis_cache

router = APIRouter(prefix="/documents", tags=["documents"])


def _best_effort(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:
        pass  # the registry is only a shortcut; has_documents() falls back to asking Qdrant


def _clear_cache(user_id: str) -> None:
    try:
        redis_cache.clear(user_id)  # documents changed -> old answers may be stale
    except Exception:
        pass


@router.post("/upload")
async def upload(file: UploadFile, user_id: str = Depends(current_user)):
    data = await file.read()  # kept in memory only, never written to disk
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ServiceError(f"File is larger than {settings.max_upload_mb} MB.", 413)
    text = extract_text(file.filename or "", data)
    chunks = chunk_text(text)
    warnings = []
    flagged = sum(1 for c in chunks if input_guard.scan(c)) if mode() != "off" else 0
    if flagged:
        warnings.append(f"{flagged} passage(s) contain text that looks like instructions aimed at an AI. "
                        "That text is removed before answering.")
    sensitive = sorted({k for c in chunks for k in pii.find(c)}) if mode() != "off" else []
    if sensitive:
        warnings.append(f"This file contains sensitive data ({', '.join(sensitive)}). "
                        "Card, Aadhaar, PAN and secrets are hidden in answers.")
    doc_id = qdrant_service.index_chunks(user_id, file.filename, chunks)
    _best_effort(doc_registry.add, user_id, doc_id)
    _clear_cache(user_id)
    return {"doc_id": doc_id, "filename": file.filename, "chunks": len(chunks), "warnings": warnings}


@router.get("")
def list_docs(user_id: str = Depends(current_user)):
    docs = qdrant_service.list_documents(user_id)
    _best_effort(doc_registry.sync, user_id, docs)
    return {"documents": docs}


@router.delete("/{doc_id}")
def delete(doc_id: str, user_id: str = Depends(current_user)):
    qdrant_service.delete_document(user_id, doc_id)
    _best_effort(doc_registry.remove, user_id, doc_id)
    _clear_cache(user_id)
    return {"deleted": doc_id}
