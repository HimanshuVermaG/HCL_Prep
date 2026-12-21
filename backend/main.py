"""FastAPI contract: /ask, /ingest, /health, /sources, /audit/{trace_id}.

Workflow contract for /ask: app.state.workflow_factory(student_id=...) returns an object whose
invoke({"question", "as_of_date", "trace_id"}) gives a state with "response" (AskResponse fields
without trace_id and as_of_date) and optionally "audit" (see backend.audit.WORKFLOW_FIELDS).
"""
import logging
import os
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request, UploadFile
from pydantic import ValidationError

from backend import audit
from backend.db import DB, connect
from backend.documents import MAX_BYTES, Source
from backend.ingest import Conflict, Store, published
from backend.schemas import AskRequest, AskResponse

log = logging.getLogger(__name__)
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b-instruct")
DEPENDENCY_ERRORS = (httpx.HTTPError, sqlite3.OperationalError, ConnectionError, TimeoutError)


@asynccontextmanager
async def lifespan(app):
    if getattr(app.state, "store", None) is None:
        app.state.store = Store(DB)
    if not hasattr(app.state, "workflow_factory"):
        app.state.workflow_factory = None
    yield


app = FastAPI(title="University Student Services Assistant", lifespan=lifespan)


def require_token(env, header):
    """Deny unless the env token is set and the header matches it. Unset means the route is closed."""
    def check(request: Request):
        expected = os.getenv(env)
        supplied = request.headers.get(header, "")
        if not expected or not secrets.compare_digest(supplied.encode(), expected.encode()):
            raise HTTPException(403, f"Send a valid {header} header. The server reads it from {env}.")
    return check


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, request: Request,
        x_student_id: str | None = Header(default=None, pattern=r"^S[0-9]{4}$")):
    trace_id = uuid4().hex
    start = time.perf_counter()
    elapsed = lambda: round(1000 * (time.perf_counter() - start), 3)
    factory = request.app.state.workflow_factory
    path = request.app.state.store.path
    state = {}
    try:
        if factory is None:
            raise HTTPException(503, "The question workflow is not configured.")
        state = factory(student_id=x_student_id).invoke(
            {"question": body.question, "as_of_date": body.as_of_date.isoformat(), "trace_id": trace_id})
        response = AskResponse.model_validate(
            {**state["response"], "trace_id": trace_id, "as_of_date": body.as_of_date})
    except Exception as exc:
        audit.save(path, audit.record(trace_id, body.as_of_date, elapsed(), workflow=state.get("audit"),
                                      error=type(exc).__name__))
        if isinstance(exc, HTTPException):
            raise
        log.exception("ask failed, trace %s", trace_id)
        code = 503 if isinstance(exc, DEPENDENCY_ERRORS) else 500
        raise HTTPException(code, f"Request failed. Trace ID: {trace_id}") from exc
    audit.save(path, audit.record(trace_id, body.as_of_date, elapsed(), response.model_dump(mode="json"),
                                  state.get("audit")))
    return response


@app.post("/ingest", dependencies=[Depends(require_token("INGEST_TOKEN", "X-Ingest-Token"))])
def ingest(request: Request, file: UploadFile, metadata: str = Form(...)):
    try:
        source = Source.model_validate_json(metadata)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Files must be at most 20 MiB.")
    media = "application/pdf" if file.content_type == "application/pdf" or data.startswith(b"%PDF-") \
        else "text/plain"
    try:
        return request.app.state.store.ingest(source, data, media)
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/health")
def health(request: Request):
    store = request.app.state.store
    checks = {"api": "ok"}
    try:
        with closing(connect(store.path)) as db:
            db.execute("SELECT count(*) FROM sources").fetchone()
        checks["sqlite"] = "ok"
    except sqlite3.Error:
        checks["sqlite"] = "unavailable"
    try:
        store.index.collection.count()
        checks["vector_store"] = "ok"
    except Exception:
        checks["vector_store"] = "unavailable"
    try:
        tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=2, trust_env=False)
        tags.raise_for_status()
        names = {m["name"] for m in tags.json()["models"]}
        checks["llm"] = "ok" if OLLAMA_MODEL in names else "model missing"
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        checks["llm"] = "unavailable"
    checks["workflow"] = "ok" if request.app.state.workflow_factory else "not configured"
    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return dict(status=status, **checks, model=OLLAMA_MODEL)


@app.get("/sources")
def sources(request: Request):
    with closing(connect(request.app.state.store.path)) as db:
        return [s.model_dump() for s in published(db).values()]


@app.get("/audit/{trace_id}", dependencies=[Depends(require_token("REVIEWER_TOKEN", "X-Reviewer-Token"))])
def get_audit(trace_id: str, request: Request):
    entry = audit.load(request.app.state.store.path, trace_id)
    if entry is None:
        raise HTTPException(404, "Unknown trace ID.")
    return entry
