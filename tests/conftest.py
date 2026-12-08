"""Tests must never talk to the real LangSmith (the developer's .env has a real key)."""
import pytest

from backend.config import settings


@pytest.fixture(autouse=True)
def _no_real_tracing(monkeypatch):
    monkeypatch.setattr(settings, "langsmith_tracing", False)
