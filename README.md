<<<<<<< HEAD
# Semantic Cache RAG

**Chat with your own documents. Repeated questions are answered instantly from a semantic cache, at zero LLM cost.**

Upload a PDF, DOCX or TXT file and ask questions about it. Each answer is grounded in your documents and shows its sources. If someone already asked a question with the same *meaning* (not just the same words), the saved answer comes back from the cache without calling the LLM.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20DB-DC244C)
![Redis](https://img.shields.io/badge/Upstash-Redis-DC382D?logo=redis&logoColor=white)
![Gemini](https://img.shields.io/badge/Google-Gemini-4285F4?logo=google&logoColor=white)
![Tests](https://img.shields.io/badge/tests-104%20passing-brightgreen)

<!-- Add a screenshot or GIF of the app here: ![Demo](docs/demo.gif) -->

---

## Why this project

Most RAG demos call the LLM for every single question, even when the same question was answered a minute ago. That is slow and costs tokens. This project adds a **semantic cache** in front of the pipeline:

- *"What is the refund policy?"* and *"How do refunds work?"* are recognised as the same question (cosine similarity ≥ 0.90).
- The second one is answered from Redis in milliseconds, with no Gemini call.
- The cache is cleared automatically when your documents change, so answers never go stale.

It also includes the parts a real product needs: login, per-user data isolation, chat history, guardrails against prompt injection and data leaks, tracing, and tests. Everything runs on **free tiers**.

## Features

| Area | What you get |
|---|---|
| **RAG over your files** | PDF / DOCX / TXT upload, chunking with overlap, vector search in Qdrant Cloud, answers with clickable sources and relevance scores |
| **Semantic cache** | Meaning-based cache in Upstash Redis, per user, 50 entries, auto-invalidated on document change, live hit-rate stats |
| **Conversational memory** | Up to 30 saved chats per user. Short follow-ups ("and for 2024?") are rewritten into standalone questions before search and caching |
| **Guardrails** | Blocks prompt injection and jailbreaks (English, Hindi, Hinglish, obfuscated text), masks PII (card, Aadhaar, PAN, phone, email, API keys), strips injected instructions from uploaded documents, filters unsafe output |
| **Observability** | LangSmith trace for every question, with a span per step, plus an admin dashboard for tokens, cost, p95 latency, cache hit rate and guardrail blocks |
| **Resilience** | Redis down → skip the cache. Qdrant down → general answer, clearly labelled and never cached. Free-tier 429 errors become friendly messages |
| **Security** | PBKDF2-hashed passwords, JWT auth, every vector filtered by `user_id`, files processed in memory only (never written to disk) |
| **UI** | Plain HTML/CSS/JS served by FastAPI. No build step, no CDN. Dark mode, mobile drawer, Ctrl+K chat search, drag-and-drop upload |

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>HTML · CSS · JS] --> API[FastAPI]
    API --> IG[Input guard<br/>injection + PII]
    IG --> C{Semantic cache<br/>Upstash Redis}
    C -- HIT ≥ 0.90 --> OG[Output guard]
    C -- MISS --> Q[Qdrant Cloud<br/>user's chunks only]
    Q --> DG[Document guard]
    DG --> G[Gemini]
    G --> OG
    OG --> S[(Save to cache)]
    OG --> U
    API -.traces.-> L[LangSmith]
```

**One question, step by step**

1. **Input guard** checks for prompt injection and masks sensitive data.
2. **Follow-up resolution** rewrites "what about it?" into a full question using the last 6 messages, only when needed.
3. **Semantic cache.** The question is embedded and compared with cached questions. On a hit, the saved answer is returned.
4. **Retrieval.** On a miss, Qdrant returns the top chunks from *this user's* documents.
5. **Document guard** removes sentences in the documents that try to instruct the AI.
6. **Gemini** answers using the context. System rules are kept separate and documents are marked untrusted.
7. **Output guard** blocks leaked secrets and masks PII, then the answer is cached.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, Pydantic Settings |
| Vector database | Qdrant Cloud (Cloud Inference embeddings, `all-MiniLM-L6-v2`, 384-d) |
| Cache, users, chats | Upstash Redis (REST) |
| LLM and query embeddings | Google Gemini (`gemini-embedding-001` for the cache) |
| Observability | LangSmith |
| Frontend | Vanilla HTML, CSS, JavaScript |
| Testing | pytest (uses fakes, so no API keys are needed) |

## Quick start

### 1. Get free API keys

| Service | Where | `.env` variables |
|---|---|---|
| Qdrant Cloud | [cloud.qdrant.io](https://cloud.qdrant.io) → free cluster → API key | `QDRANT_URL`, `QDRANT_API_KEY` |
| Upstash Redis | [console.upstash.com](https://console.upstash.com) → Redis → REST API | `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` |
| Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `GEMINI_API_KEY` |
| LangSmith *(optional)* | [smith.langchain.com](https://smith.langchain.com) | `LANGSMITH_API_KEY` |

### 2. Run locally

```bash
git clone https://github.com/<your-username>/semantic-cache-rag.git
cd semantic-cache-rag

python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt

copy .env.example .env          # macOS/Linux: cp .env.example .env   (then fill in your keys)
python check_services.py        # every service should print [OK]
uvicorn backend.main:app --port 8000
```

Open **http://127.0.0.1:8000**. The API docs are at `/docs`.

> Without keys the app still starts. Users and the cache are kept in memory, and the UI shows which service is missing.

### 3. Run the tests

```bash
python -m pytest tests -q
```

## Configuration

All settings are in `.env` (see [`.env.example`](.env.example)). The most useful ones:

| Variable | Default | Meaning |
|---|---|---|
| `CACHE_SIMILARITY_THRESHOLD` | `0.90` | How similar two questions must be to share a cached answer |
| `CACHE_TTL_SECONDS` | `604800` | Cache lifetime (7 days) |
| `MAX_UPLOAD_MB` | `5` | Upload size limit |
| `REQUIRE_DOCUMENTS` | `true` | Chat stays locked until the user uploads a document (enforced on the server with HTTP 409) |
| `GUARDRAILS_MODE` | `block` | `block` enforces, `warn` only reports, `off` disables |
| `GUARDRAILS_MASK_INPUT_PII` | `true` | Mask sensitive data in questions before they reach Gemini |
| `GEMINI_THINKING_LEVEL` | `minimal` | Limits thinking tokens, which cuts cost and latency |
| `ADMIN_USERS` | *(empty)* | Comma-separated usernames allowed to open the LangSmith dashboard |
| `LANGSMITH_SEND_CONTENT` | `true` | `false` sends only timings and sizes, never question or answer text |

## Deploy for free (Render)

FastAPI serves the UI as well, so you deploy a single web service:

- **Build command:** `pip install -r backend/requirements.txt`
- **Start command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- **Environment:** add every variable from `.env.example`

Free instances sleep when idle, so the first request can take about 50 seconds. The UI tells the user when this happens.

## Project structure

```
semantic-rag/
├── backend/
│   ├── main.py                  # FastAPI app, serves the API and the frontend
│   ├── config.py                # all settings from .env
│   ├── tracing.py               # LangSmith tracing with PII scrubbing
│   ├── routes/                  # auth, chat, conversations, documents, observability
│   ├── services/
│   │   ├── rag_service.py       # the full question pipeline
│   │   ├── redis_cache.py       # semantic cache, stats, users
│   │   ├── qdrant_service.py    # document indexing and per-user search
│   │   ├── llm_service.py       # Gemini answers and follow-up rewriting
│   │   └── ...
│   ├── guardrails/              # input, output, document and PII guards
│   └── document_processor/      # PDF/DOCX/TXT extraction and chunking
├── frontend/                    # index.html, style.css, app.js
├── tests/                       # 104 pytest tests
├── check_services.py            # checks the connection to each cloud service
└── .env.example
```

## Limitations

- Scanned PDFs (images only) are not supported, because there is no OCR.
- Guardrails are rule-based. They are fast and free and they lower risk, but they cannot remove it.
- The cache compares vectors in Python, which works well at 50 entries per user but would need a vector index at larger scale.
- Free-tier quotas apply: Gemini has a daily limit, and LangSmith allows about 5,000 traces a month.

## Roadmap

- [ ] OCR for scanned PDFs
- [ ] Streaming responses
- [ ] Hybrid search (BM25 + vectors) and re-ranking
- [ ] Docker image

## License

MIT. See [LICENSE](LICENSE).
=======
# Semantic-RAG-AI
RAG chatbot for your PDFs and DOCX files with a semantic cache: repeated questions are answered instantly without an LLM call. FastAPI · Qdrant · Upstash Redis · Gemini · guardrails · LangSmith tracing. Runs on free tiers.
>>>>>>> de377a06b6e46945dad49e36807f89b6e8817e1c
