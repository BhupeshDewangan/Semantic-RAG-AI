"""Admin-only dashboard API: reads the traces LangSmith has stored and turns them into numbers.

The LangSmith key stays on the server; the browser only ever sees these summaries.
"""
import itertools
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from backend import tracing
from backend.config import settings
from backend.errors import ServiceError, friendly
from backend.routes.auth import current_user, is_admin

router = APIRouter(prefix="/langsmith", tags=["langsmith"])
RunId = Path(pattern=r"^[0-9a-fA-F-]{36}$")

MAX_RUNS = 500          # newest traces read per request (keeps free-tier API use small)
PAGE_SIZE = 100         # LangSmith returns at most 100 runs per request
CACHE_SECONDS = 30      # dashboard reads are cached so refreshing does not hammer LangSmith
_cache: dict = {}
_FIELDS = ["id", "name", "start_time", "end_time", "status", "error", "inputs", "extra", "tags", "trace_id",
           "total_tokens", "prompt_tokens", "completion_tokens", "total_cost"]


def admin_user(user_id: str = Depends(current_user)) -> str:
    if not is_admin(user_id):
        raise HTTPException(403, "The LangSmith dashboard is only available to admins (see ADMIN_USERS).")
    return user_id


def _configured() -> bool:
    return bool(settings.langsmith_api_key)


def _cached(key: tuple, fresh: bool, fn):
    hit = _cache.get(key)
    if hit and not fresh and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    try:
        value = fn()
    except ServiceError:
        raise
    except Exception as e:
        raise friendly("LangSmith", e)
    _cache[key] = (time.time(), value)
    return value


def _latency(run) -> float | None:
    if run.start_time and run.end_time:
        return round((run.end_time - run.start_time).total_seconds(), 2)
    return None


def _row(run) -> dict:
    meta = (run.extra or {}).get("metadata") or {}
    question = (run.inputs or {}).get("question") if isinstance(run.inputs, dict) else None
    failed = bool(run.error) or run.status == "error"
    return {"id": str(run.id), "started": run.start_time.isoformat() if run.start_time else None,
            "question": question, "mode": meta.get("mode") or ("error" if failed else "unknown"),
            "cache_hit": bool(meta.get("cache_hit")), "user": meta.get("user_id"),
            "guardrail_stage": meta.get("guardrail_stage"), "latency_s": _latency(run),
            "tokens_in": run.prompt_tokens or 0, "tokens_out": run.completion_tokens or 0,
            "tokens_total": run.total_tokens or 0,
            "cost": float(run.total_cost) if run.total_cost is not None else None,
            "status": "error" if failed else "ok", "error": (run.error or "")[:200] or None}


def _roots(days: int) -> list[dict]:
    client = tracing.get_client()
    start = datetime.now(timezone.utc) - timedelta(days=days)
    runs = client.list_runs(project_name=settings.langsmith_project, is_root=True, start_time=start,
                            limit=PAGE_SIZE, select=_FIELDS)  # pages through results as we iterate
    return [_row(r) for r in itertools.islice(runs, MAX_RUNS) if r.name == "ask"]  # only real questions


def _percentile(sorted_values: list[float], p: float) -> float:
    return sorted_values[int(p * (len(sorted_values) - 1))] if sorted_values else 0.0


def _project_url() -> str | None:
    def fetch():
        try:
            return tracing.get_client().read_project(project_name=settings.langsmith_project).url
        except Exception:
            return None
    return _cached(("project_url",), False, fetch)


def _not_configured() -> dict:
    return {"configured": False, "message": "LangSmith is not configured. Set LANGSMITH_API_KEY, "
            "LANGSMITH_PROJECT and LANGSMITH_TRACING=true in .env, then restart the server."}


@router.get("/summary")
def summary(days: int = Query(7, ge=1, le=30), fresh: bool = False, _: str = Depends(admin_user)):
    if not _configured():
        return _not_configured()
    rows = _cached(("roots", days), fresh, lambda: _roots(days))
    n = len(rows)
    lat = sorted(r["latency_s"] for r in rows if r["latency_s"] is not None)
    errors = sum(r["status"] == "error" for r in rows)
    blocked = sum(r["mode"] == "blocked" for r in rows)
    hits = sum(r["cache_hit"] for r in rows)
    daily = {(datetime.now(timezone.utc) - timedelta(days=i)).date().isoformat(): {"questions": 0, "tokens_in": 0, "tokens_out": 0}
             for i in range(days - 1, -1, -1)}
    for r in rows:
        day = (r["started"] or "")[:10]
        if day in daily:
            daily[day]["questions"] += 1
            daily[day]["tokens_in"] += r["tokens_in"]
            daily[day]["tokens_out"] += r["tokens_out"]
    costs = [r["cost"] for r in rows if r["cost"] is not None]
    return {
        "configured": True, "project": settings.langsmith_project, "days": days,
        "project_url": _project_url(), "truncated": n >= MAX_RUNS,
        "totals": {"questions": n, "tokens_in": sum(r["tokens_in"] for r in rows),
                   "tokens_out": sum(r["tokens_out"] for r in rows),
                   "tokens_total": sum(r["tokens_total"] for r in rows),
                   "cost": round(sum(costs), 4) if costs else None,
                   "errors": errors, "error_rate": round(errors / n, 3) if n else 0.0,
                   "blocked": blocked, "cache_hits": hits, "cache_hit_rate": round(hits / n, 3) if n else 0.0},
        "latency": {"avg": round(sum(lat) / len(lat), 2) if lat else 0.0, "p50": _percentile(lat, 0.5),
                    "p95": _percentile(lat, 0.95), "max": lat[-1] if lat else 0.0},
        "modes": dict(Counter(r["mode"] for r in rows)),
        "daily": [{"date": d, **v} for d, v in daily.items()],
    }


@router.get("/runs")
def runs(days: int = Query(7, ge=1, le=30), limit: int = Query(25, ge=1, le=100), fresh: bool = False,
         _: str = Depends(admin_user)):
    if not _configured():
        return _not_configured()
    rows = _cached(("roots", days), fresh, lambda: _roots(days))
    return {"configured": True, "runs": sorted(rows, key=lambda r: r["started"] or "", reverse=True)[:limit]}


@router.get("/runs/{run_id}")
def run_detail(run_id: str = RunId, _: str = Depends(admin_user)):
    if not _configured():
        return _not_configured()

    def fetch():
        client = tracing.get_client()
        root = client.read_run(run_id)
        steps = sorted(client.list_runs(project_name=settings.langsmith_project, trace_id=root.trace_id),
                       key=lambda r: r.start_time)
        try:
            url = client.get_run_url(run=root, project_name=settings.langsmith_project)
        except Exception:
            url = None
        return root, steps, url

    root, steps, url = _cached(("detail", run_id), False, fetch)
    return {"configured": True, "run": _row(root), "url": url, "steps": [
        {"name": s.name, "type": s.run_type, "latency_s": _latency(s), "tokens_in": s.prompt_tokens or 0,
         "tokens_out": s.completion_tokens or 0,
         "cost": float(s.total_cost) if s.total_cost is not None else None,
         "error": (s.error or "")[:300] or None, "root": str(s.id) == str(root.id),
         "model": ((s.extra or {}).get("metadata") or {}).get("ls_model_name")} for s in steps]}
