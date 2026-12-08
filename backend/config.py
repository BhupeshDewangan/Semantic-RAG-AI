from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All secrets come from environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_collection: str = "semantic_rag_docs"
    qdrant_embed_model: str = "sentence-transformers/all-minilm-l6-v2"
    embed_dim: int = 384

    upstash_redis_rest_url: str = ""
    upstash_redis_rest_token: str = ""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    # How much Gemini "thinks" before answering. Thinking tokens are billed as output and add latency.
    # "minimal" cuts them to ~0 for document Q&A. Empty = use the model's own default.
    gemini_thinking_level: str = "minimal"

    jwt_secret: str = "dev-secret"
    cache_similarity_threshold: float = 0.90
    cache_ttl_seconds: int = 604800
    max_upload_mb: int = 5
    require_documents: bool = True   # chatting needs at least one uploaded document

    # block = enforce | warn = only report | off = disabled
    guardrails_mode: str = "block"
    guardrails_mask_input_pii: bool = True

    # LangSmith tracing + dashboard. Tracing turns on when the API key is set and LANGSMITH_TRACING is true.
    langsmith_api_key: str = ""
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    langsmith_project: str = "semantic-rag"
    langsmith_tracing: bool = True
    langsmith_send_content: bool = True   # false = send only sizes/timings, never question or answer text
    admin_users: str = ""                 # comma separated usernames allowed to open the LangSmith dashboard


settings = Settings()
