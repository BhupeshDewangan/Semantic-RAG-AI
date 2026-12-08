class ServiceError(Exception):
    """An error with a message that is safe to show to the user."""

    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def friendly(service: str, exc: Exception) -> ServiceError:
    """Turn a raw SDK exception into a short user-facing error (handles free-tier limits)."""
    text = str(exc)
    if "429" in text or "RESOURCE_EXHAUSTED" in text or ("rate" in text.lower() and "limit" in text.lower()):
        return ServiceError(f"{service} free-tier limit reached. Please wait a minute and try again.", 429)
    return ServiceError(f"{service} is unavailable right now ({type(exc).__name__}).", 503)


class ContentBlocked(Exception):
    """Gemini's own safety filter refused to answer."""
