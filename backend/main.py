import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import tracing
from backend.config import settings
from backend.errors import ServiceError
from backend.routes import auth, chat, conversations, documents, observability
from backend.services import qdrant_service, redis_cache

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def _warm_up() -> None:
    """Open the HTTPS connections once at startup so the first real question is not slow."""
    with tracing.off():  # warm-up calls must not show up as questions in LangSmith
        for step in (lambda: redis_cache.get_client().get("warmup"),
                     lambda: qdrant_service.search("_warmup", "warm up")):  # never Gemini: it has a daily quota
            try:
                step()
            except Exception:
                pass  # not configured or temporarily down: real requests report it properly


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=_warm_up, daemon=True).start()
    yield
    tracing.flush()


app = FastAPI(title="Semantic Cache RAG", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(observability.router)


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/health")
def health():
    """Shows which cloud services are configured (does not call them)."""
    return {
        "status": "ok",
        "qdrant_configured": bool(settings.qdrant_url and settings.qdrant_api_key),
        "redis_configured": redis_cache.is_persistent(),
        "gemini_configured": bool(settings.gemini_api_key),
    }


# The HTML/CSS/JS frontend is served by FastAPI itself (one server, no CORS needed).
# Mounted last so it never shadows the API routes above.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")
