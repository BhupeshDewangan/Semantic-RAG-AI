"""Turn uploaded bytes into plain text and chunks. Nothing is written to disk."""
import io

from backend.errors import ServiceError

ALLOWED = {".pdf", ".docx", ".txt"}


def extract_text(filename: str, data: bytes) -> str:
    ext = "." + filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ALLOWED:
        raise ServiceError("Only PDF, DOCX and TXT files are supported.", 400)
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
        elif ext == ".docx":
            from docx import Document
            text = "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
        else:
            text = data.decode("utf-8", errors="ignore")
    except Exception as e:
        raise ServiceError(f"Could not read '{filename}': {type(e).__name__}.", 400)
    text = text.strip()
    if not text:
        raise ServiceError(f"No readable text found in '{filename}' (scanned PDFs are not supported).", 400)
    return text


def chunk_text(text: str, size: int = 1000, overlap: int = 150) -> list[str]:
    """Split text into overlapping chunks, preferring to cut at whitespace."""
    text = " ".join(text.split())
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start + size // 2, end)
            end = cut if cut != -1 else end
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]
