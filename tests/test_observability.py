"""LangSmith dashboard + tracing tests. LangSmith itself is replaced by a fake: no network, no real key."""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend import tracing
from backend.config import settings
from backend.routes import observability
from tests.test_flow import env, signup  # noqa: F401  (env is a fixture)

NOW = datetime.now(timezone.utc)


def make_run(name="ask", mins_ago=5, secs=2.0, mode="rag", hit=False, error=None, tin=100, tout=50,
             cost=0.001, question="what is x?", trace=None, run_type="chain", **meta):
    start = NOW - timedelta(minutes=mins_ago)
    rid = uuid.uuid4()
    return SimpleNamespace(
        id=rid, trace_id=trace or rid, name=name, run_type=run_type, start_time=start,
        end_time=start + timedelta(seconds=secs), status="error" if error else "success", error=error,
        inputs={"question": question}, tags=[], total_tokens=tin + tout, prompt_tokens=tin,
        completion_tokens=tout, total_cost=cost,
        extra={"metadata": {"mode": mode, "cache_hit": hit, "user_id": "alice", **meta}})


class FakeLangSmith:
    def __init__(self, roots, children=()):
        self.roots, self.children, self.calls = roots, list(children), 0

    def list_runs(self, **kw):
        self.calls += 1
        if kw.get("trace_id"):
            return [r for r in self.roots + self.children if r.trace_id == kw["trace_id"]]
        return list(self.roots)

    def read_run(self, run_id):
        return next(r for r in self.roots if str(r.id) == run_id)

    def get_run_url(self, **kw):
        return "https://smith.example/run"

    def read_project(self, **kw):
        return SimpleNamespace(url="https://smith.example/project")


@pytest.fixture
def dash(env, monkeypatch):  # noqa: F811
    client, _, _ = env
    observability._cache.clear()
    monkeypatch.setattr(settings, "langsmith_api_key", "lsv2_test")
    monkeypatch.setattr(settings, "admin_users", "alice")
    fake = FakeLangSmith([
        make_run(mins_ago=10, secs=2.0, mode="rag", tin=100, tout=50),
        make_run(mins_ago=20, secs=1.0, mode="cache", hit=True, tin=0, tout=0, cost=None),
        make_run(mins_ago=30, secs=0.1, mode="blocked", tin=0, tout=0, cost=None, guardrail_stage="input"),
        make_run(mins_ago=40, secs=9.0, mode="general", error="boom", tin=200, tout=100, cost=0.002),
        make_run(name="stray_span", mins_ago=1),  # not a question: must be ignored
    ])
    monkeypatch.setattr(tracing, "get_client", lambda: fake)
    return client, fake, signup(client, "alice")


def test_only_admins_can_open_the_dashboard(dash):
    client, _, alice = dash
    bob = signup(client, "bob")
    assert client.get("/langsmith/summary").status_code == 401
    assert client.get("/langsmith/summary", headers=bob).status_code == 403
    assert client.get("/langsmith/runs", headers=bob).status_code == 403
    assert client.get("/langsmith/summary", headers=alice).status_code == 200
    me = client.get("/auth/me", headers=alice).json()
    assert me["username"] == "alice" and me["is_admin"] is True
    assert client.get("/auth/me", headers=bob).json()["is_admin"] is False


def test_not_configured_is_explained(dash, monkeypatch):
    client, _, alice = dash
    monkeypatch.setattr(settings, "langsmith_api_key", "")
    r = client.get("/langsmith/summary", headers=alice).json()
    assert r["configured"] is False and "LANGSMITH_API_KEY" in r["message"]


def test_summary_numbers(dash):
    client, _, alice = dash
    s = client.get("/langsmith/summary?days=7", headers=alice).json()
    t = s["totals"]
    assert t["questions"] == 4  # the stray span is ignored
    assert (t["tokens_in"], t["tokens_out"], t["tokens_total"]) == (300, 150, 450)
    assert t["cost"] == 0.003 and t["errors"] == 1 and t["error_rate"] == 0.25
    assert t["blocked"] == 1 and t["cache_hits"] == 1 and t["cache_hit_rate"] == 0.25
    assert s["modes"] == {"rag": 1, "cache": 1, "blocked": 1, "general": 1}  # an errored run keeps its mode
    assert s["latency"]["max"] == 9.0 and s["latency"]["avg"] == pytest.approx(3.025, abs=0.01)
    assert len(s["daily"]) == 7 and sum(d["questions"] for d in s["daily"]) == 4
    assert s["project_url"] == "https://smith.example/project" and s["project"] == "semantic-rag"


def test_recent_runs_are_newest_first_and_limited(dash):
    client, _, alice = dash
    runs = client.get("/langsmith/runs?limit=2", headers=alice).json()["runs"]
    assert [r["mode"] for r in runs] == ["rag", "cache"]
    assert runs[0]["tokens_total"] == 150 and runs[0]["status"] == "ok" and runs[0]["question"] == "what is x?"
    failed = [r for r in client.get("/langsmith/runs", headers=alice).json()["runs"] if r["status"] == "error"]
    assert failed[0]["error"] == "boom"


def test_run_detail_lists_every_step(dash):
    client, fake, alice = dash
    root = fake.roots[0]
    fake.children = [make_run(name="gemini.generate", run_type="llm", trace=root.trace_id, mins_ago=9.9,
                              tin=100, tout=50, ls_model_name="gemini-3.5-flash"),
                     make_run(name="qdrant_search", run_type="retriever", trace=root.trace_id, mins_ago=9.95,
                              tin=0, tout=0, cost=None)]
    d = client.get(f"/langsmith/runs/{root.id}", headers=alice).json()
    assert d["url"] == "https://smith.example/run" and d["run"]["id"] == str(root.id)
    assert [s["name"] for s in d["steps"]] == ["ask", "qdrant_search", "gemini.generate"]
    assert d["steps"][0]["root"] is True and d["steps"][2]["model"] == "gemini-3.5-flash"
    assert client.get("/langsmith/runs/not-a-uuid", headers=alice).status_code == 422


def test_reads_are_cached_and_refresh_bypasses_the_cache(dash):
    client, fake, alice = dash
    client.get("/langsmith/summary", headers=alice)
    client.get("/langsmith/summary", headers=alice)
    client.get("/langsmith/runs", headers=alice)
    assert fake.calls == 1
    client.get("/langsmith/summary?fresh=true", headers=alice)
    assert fake.calls == 2


def test_langsmith_outage_is_a_friendly_error(dash, monkeypatch):
    client, fake, alice = dash

    def down(**kw):
        raise ConnectionError("network unreachable")

    monkeypatch.setattr(fake, "list_runs", down)
    r = client.get("/langsmith/summary?fresh=true", headers=alice)
    assert r.status_code == 503 and "LangSmith is unavailable" in r.json()["detail"]


# ───────────── what is allowed to leave the machine ─────────────
def test_scrub_masks_sensitive_data_secrets_and_vectors(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "my-gemini-key-123456")
    out = tracing.scrub({"question": "call 98765 43210, PAN ABCDE1234F, mail a@b.com",
                         "log": "key=my-gemini-key-123456", "vec": [0.1] * 384, "n": 5,
                         "nested": [{"card": "4111 1111 1111 1111"}]})
    assert out["question"] == "call [PHONE], PAN [PAN], mail [EMAIL]"
    assert "my-gemini-key" not in out["log"] and "[SECRET]" in out["log"]
    assert out["vec"] == "<vector of 384 numbers>" and out["n"] == 5
    assert out["nested"][0]["card"] == "[CARD]"
    assert len(tracing.scrub("x" * 5000)) < 2100


def test_scrub_can_hide_all_text(monkeypatch):
    monkeypatch.setattr(settings, "langsmith_send_content", False)
    out = tracing.scrub({"question": "private words", "sources": [1, 2, 3], "latency": 1.5})
    assert out == {"question": "<text, 13 chars>", "sources": "<3 items>", "latency": 1.5}


def test_tracing_is_a_passthrough_when_off(monkeypatch):
    monkeypatch.setattr(settings, "langsmith_api_key", "")
    calls = []

    @tracing.traced("demo")
    def f(x):
        calls.append(x)
        return x * 2

    assert f(21) == 42 and calls == [21] and not tracing.enabled()
    monkeypatch.setattr(settings, "langsmith_api_key", "lsv2_test")
    monkeypatch.setattr(settings, "langsmith_tracing", True)
    assert tracing.enabled()
    with tracing.off():
        assert not tracing.enabled()
