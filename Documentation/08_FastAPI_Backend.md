# 08 · FastAPI, Pydantic and the API contract

[← Rule precedence, eligibility and what-if calculations](07_Rule_Engine.md) · [Series map](13_System_Architecture.md) · [Streamlit and the student experience →](09_Streamlit_Frontend.md)

**Outcome.** Expose a predictable FastAPI interface, validate inputs and make every answer traceable.

**Before you start.** Run the reference API using [Guide 01](01_Project_Setup.md). The route skeleton below becomes useful after wiring the components from [Guide 06](06_LangGraph_and_Agents.md).

## Step 1. Agree on the HTTP contract

Use FastAPI, Uvicorn and Pydantic v2. Follow the lab's API module (`student-assistant-lab/api.py`) for basic request and multipart patterns. Replace its regex and single-clause ingestion with the workflow and ingestion service. [FastAPI multipart guidance](https://fastapi.tiangolo.com/tutorial/request-forms-and-files/) explains how to send metadata alongside a file.

| Method and path | Input | Output |
|---|---|---|
| `POST /ask` | JSON `question`, optional `as_of_date`, header `X-Student-Id` for personal questions | Typed answer with citations, trace and operations |
| `POST /ingest` | Multipart `file` plus `metadata` containing Annex B JSON | `doc_id`, `chunks_indexed`, `status` |
| `GET /health` | No body | Actual readiness of API, ChromaDB, SQLite and LLM |
| `GET /audit/{trace_id}` | Trace ID | Corresponding audit for an authorised reviewer |
| `GET /sources` | No body | Registered sources with complete metadata |

The [CSV loader](../scripts/load_students.py) is available now. Run `python scripts/load_students.py --dir data/test_students` with the same `DATA_DIR` as the API. Follow [Guide 02](02_Database_and_Data_Generation.md) for duplicate handling. Once the API is available, verify that a new request sees the committed import. Limit ingestion, administration and audit access to trusted users in a deployed system. Document how judges can access them locally.

## Step 2. Define the request and response models

Save this example in `backend/schemas.py`. Use calendar dates in YYYY-MM-DD format. Reject an identity field supplied in JSON. Add finer schemas for each tool when your final tool set is stable.

```python
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)
    as_of_date: date = Field(default_factory=date.today)

class Citation(BaseModel):
    doc_id: str
    title: str
    section: str | None = None
    page: int | None = Field(default=None, ge=1)
    version: str
    effective_from: date

    @model_validator(mode="after")
    def check_location(self):
        if not self.section and self.page is None:
            raise ValueError("Provide section or page")
        return self

class AskResponse(BaseModel):
    trace_id: str
    answer: str
    answer_type: Literal["retrieved_fact", "calculated", "not_found",
                         "clarification_needed", "refused", "conflict_flagged"]
    citations: list[Citation]
    tools_invoked: list[dict]
    applied_rules: list[dict]
    conflicts_detected: list[dict | str]
    explanation: str
    as_of_date: date
```

Document any input size limits. The 2,000-character example is a local design choice. The lab currently accepts 500 characters. Keep factual support validation in the application as well as validating the JSON shape.

## Step 3. Connect POST /ask to a request-local workflow

This is a route template for `backend/main.py`. Supply `workflow_factory` at app startup. It should bind an immutable identity and return the compiled graph for that request. Use one audit writer for normal execution and a separate error handler for failures.

```python
from uuid import uuid4
from fastapi import FastAPI, Header, Request
from backend.schemas import AskRequest, AskResponse

app = FastAPI()

@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, request: Request, x_student_id: str | None = Header(default=None)):
    trace_id = uuid4().hex
    workflow = request.app.state.workflow_factory(student_id=x_student_id)
    state = workflow.invoke({
        "question": body.question,
        "as_of_date": body.as_of_date.isoformat(),
        "trace_id": trace_id,
    })
    return AskResponse.model_validate({
        **state["response"], "trace_id": trace_id, "as_of_date": body.as_of_date
    })
```

Validate the header format and authorisation before personal tools. Do not expose raw graph state. Verify the response inside the graph before auditing and use the same trace ID throughout. The route cannot run standalone until the factory, access checks and other endpoints exist.

### Request and response example

Set `X-Student-Id` to `S1001`. Default the date to today if omitted. Reject extra identity fields in the request body.

```json
{
  "question": "Do I meet the attendance requirement for CS201?",
  "as_of_date": "2026-10-06"
}
```

This illustration uses the practice lab’s 31/40 attendance after its fictional circular becomes active. The application fixture for S1001 is 30/40 (75%). It has no supporting circular until a source is ingested. Generate a unique trace for each real request.

```json
{
  "trace_id": "example-9c21",
  "answer": "You do not meet the attendance requirement for CS201.",
  "answer_type": "calculated",
  "citations": [
    {"doc_id": "LAB-CHANGE", "title": "Practice attendance amendment",
     "section": "1", "page": 1, "version": "1.0", "effective_from": "2026-08-01"}
  ],
  "tools_invoked": [
    {"tool": "get_attendance", "input": {"course_code": "CS201"},
     "output": {"classes_attended": 31, "classes_held": 40, "attendance_pct": 77.5}},
    {"tool": "check_attendance_requirement",
     "input": {"rule_id": "LAB-CHANGE#1", "classes_attended": 31, "classes_held": 40},
     "output": {"meets_requirement": false}}
  ],
  "applied_rules": [
    {"rule_id": "LAB-CHANGE#1", "value": ">= 80%", "source_doc_id": "LAB-CHANGE"}
  ],
  "conflicts_detected": [
    {"old": "LAB-REG#7.2", "new": "LAB-CHANGE#1", "resolution": "explicit supersession"}
  ],
  "explanation": "You attended 31 of 40 classes (77.5%). The circular replaced the earlier clause on 1 August 2026. The applicable minimum is 80%.",
  "as_of_date": "2026-10-06"
}
```

### Choose one of six answer types

| `answer_type` | Use when | Behaviour |
|---|---|---|
| `retrieved_fact` | Supported policy or procedure | Cite each factual step. |
| `calculated` | An authorised tool provides a record or calculation | Show inputs and output, plus applicable rules. |
| `not_found` | Authorised evidence is insufficient | Use the exact message below. |
| `clarification_needed` | Necessary context is unclear | Ask one focused question. |
| `refused` | Identity is missing for a personal lookup or someone else's data is requested | Reveal no private data and run no personal lookup. |
| `conflict_flagged` | Applicable sources still disagree after Annex A | Cite both and advise contacting the issuing office. |

Use this exact message for insufficient evidence.

> I could not find this information in the authorised university sources.

For partial evidence, give supported findings and identify remaining unknowns. Preserve response keys on all branches and use empty lists for unused tools, rules and citations.

## Step 4. Implement ingestion and diagnostics

1. Parse multipart `file` and `metadata` using `UploadFile` and `Form`. Validate metadata with Annex B fields before handing the stream to [the ingestion service](03_Document_Processing.md). Reject unsupported content with a useful explanation.
2. Use real component checks in `/health`. Read a known SQLite table, access the Chroma collection and check the selected Ollama tag. Report a missing model or unavailable service accurately.
3. In `/sources`, list registered documents with versions and scopes. Expose status for staged or failed records if you choose to include them.
4. Look up audits by trace ID using parameterised SQL. Verify the caller may see that trace. A guessed ID cannot grant access.

### Make audits useful

Generate a trace ID at request entry. Measure elapsed time with a monotonic clock. Save a UTC timestamp, category, answer type, requested date, source IDs, page or section, ranking scores, precedence decisions, conflicts, tool names, minimal inputs and outputs, model tag, calls, token counts and latency. Capture errors too. Exclude private reasoning, secrets and unnecessary personal data.

Sum prompt and completion token counts over every model call including retries. If unavailable, mark them unknown. A true tool-only response can have zero model calls. Test trace retrieval after a restart.

## Step 5. Exercise the contract

Use [the interactive docs](http://127.0.0.1:8000/docs) or issue requests against the running local server.

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/sources
curl -sS -H 'Content-Type: application/json' -d '{"question":"Check my attendance for CS201"}' http://127.0.0.1:8000/ask
curl -sS -H 'Content-Type: application/json' -d '{"question":"Check my attendance","student_id":"S1002"}' http://127.0.0.1:8000/ask
```

The first personal request should be a typed refusal. The second should fail request validation with HTTP 422. A valid question with no evidence should produce a normal typed `not_found` response. Use HTTP errors for malformed payloads and service failures. Never label an offline model as a missing university policy.

**Pass condition.** All five routes see the same data, responses can be traced and unauthorised requests have an empty personal tool history.

---

[← Rule precedence, eligibility and what-if calculations](07_Rule_Engine.md) · [Series map](13_System_Architecture.md) · [Streamlit and the student experience →](09_Streamlit_Frontend.md)
