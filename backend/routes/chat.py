from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.routes.auth import current_user
from backend.services import doc_registry, rag_service, redis_cache

router = APIRouter(tags=["chat"])


class Question(BaseModel):
    question: str


@router.post("/ask")
def ask(q: Question, user_id: str = Depends(current_user)):
    text = q.question.strip()
    if not text:
        raise HTTPException(400, "Please type a question.")
    if len(text) > 1000:
        raise HTTPException(400, "Question is too long (max 1000 characters).")
    doc_registry.require_documents(user_id)
    return rag_service.ask(user_id, text)


@router.get("/stats")
def stats(user_id: str = Depends(current_user)):
    return redis_cache.stats(user_id)
