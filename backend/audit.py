"""Annex D audit records, one per /ask request, keyed by trace ID."""
import json
from contextlib import closing
from datetime import datetime, timezone

from backend.db import connect

# Workflow-supplied fields kept in the record. Anything else (raw state, prompts, reasoning) is dropped.
WORKFLOW_FIELDS = ("question_category", "reason_code", "sources_retrieved", "precedence",
                   "model", "llm_calls", "tokens")


def record(trace_id, as_of_date, latency_ms, response=None, workflow=None, error=None):
    workflow = workflow or {}
    response = response or {}
    return dict(
        trace_id=trace_id,
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        as_of_date=str(as_of_date),
        question_category=workflow.get("question_category"),
        answer_type=response.get("answer_type"),
        reason_code=workflow.get("reason_code"),
        sources_retrieved=workflow.get("sources_retrieved", []),
        precedence=workflow.get("precedence", []),
        tools_invoked=response.get("tools_invoked", []),
        applied_rules=response.get("applied_rules", []),
        conflicts_detected=response.get("conflicts_detected", []),
        model=workflow.get("model"),
        llm_calls=workflow.get("llm_calls", 0),
        tokens=workflow.get("tokens", "unknown"),
        latency_ms=latency_ms,
        error=error,
    )


def save(path, entry):
    with closing(connect(path)) as db, db:
        db.execute("INSERT INTO audits VALUES (?,?)", (entry["trace_id"], json.dumps(entry, default=str)))


def load(path, trace_id):
    with closing(connect(path)) as db:
        row = db.execute("SELECT record FROM audits WHERE trace_id=?", (trace_id,)).fetchone()
    return json.loads(row[0]) if row else None
