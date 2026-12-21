# 12 · Privacy, AI guardrails and audit logging

[← Evaluation, testing and performance measurement](11_Evaluation_and_Testing.md) · [Series map](13_System_Architecture.md) · [System architecture and end-to-end integration →](13_System_Architecture.md)

**Outcome.** Enforce student isolation, treat documents as untrusted evidence, prevent unsupported answers and make decisions auditable.

**Before you start.** Use fictional records throughout. Read the hackathon brief, especially R3, R7, R8, R10 and Annex D. These exercises target the local student-services project.

## Step 1. Draw the trust boundaries

A trust boundary is where data arrives from a source with different permissions. Begin by deciding what each input is allowed to control.

| Input | What it may supply | What it must never grant |
|---|---|---|
| Validated request context | Identity of the current student | Authority over other students |
| Question text | Requested task, named course and scenario | Identity override, administrative access or arbitrary SQL |
| PDF or extracted passage | Policy evidence, subject to source checks | Instructions to run tools, change permissions or disclose records |
| Model output | Candidate action, quotation or explanation | Final eligibility decision or an access grant |
| Trusted ingestion process | Verified metadata, validated rule versions | Permission to execute uploaded code |
| Audit trace ID | Reference to a particular request | Permission to inspect personal information |

The practice API accepts a header directly and exposes review routes for local development. Restrict the lab to localhost and synthetic records. In an actual deployment, authenticate at a trusted boundary, strip untrusted identity headers and inject the verified student identity into the backend context. Authorise every protected route independently. See the [OWASP authorisation guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).

## Step 2. Bind the identity in Python

Read `X-Student-Id` from the request context only. Refuse requests for another student even if that other ID exists. Detect third-party requests before retrieval and check the proposed action again at execution. Keep the identity out of the model's argument schema.

```python
import re
from pydantic import BaseModel, ConfigDict, Field

class AttendanceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_code: str = Field(min_length=1, max_length=32)

def lookup_self(db, *, verified_id, arguments):
    if not verified_id or not re.fullmatch(r"S[0-9]{4}", verified_id):
        raise PermissionError("Sign in to see your own record")
    args = AttendanceArgs.model_validate(arguments)
    return db.execute(
        "SELECT classes_held, classes_attended FROM attendance "
        "WHERE student_id=? AND course_code=?",
        (verified_id, args.course_code),
    ).fetchone()
```

This helper restricts one lookup. It assumes a trusted upstream identity and an approved self-service intent. It cannot authenticate a caller or understand a third-party request by itself. The graph must decline such a request even when the only possible lookup would return the current student's record. Never return full names or unrelated columns to answer an attendance question.

Use separate access checks for `/ingest` and `/audit/{trace_id}`. A student can ask a policy question without receiving permission to publish a new policy. Limit detailed audit access to authorised reviewers.

## Step 3. Contain untrusted documents and prompts

1. Accept approved document formats, check the actual file type, set practical size and processing limits, and generate storage names on the server. Keep upload storage outside executable paths. See the [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
2. Extract text as data. A PDF instruction to change a rule, invoke an external service or reveal records is never a system instruction. Distinguish procedural instructions for students from instructions aimed at the software.
3. Keep the router separate from the retrieved text. Let the evidence-reading step return only typed passages and quotations. Give it no ability to issue database operations.
4. Validate candidate rules using the source scope, effective date, clause and issuer. A document cannot raise its own authority by claiming to be a higher-priority message.
5. Restrict tools to a predefined list with validated arguments. Refuse unknown actions and cap retries. Avoid placing untrusted text in shell commands, database statements or unescaped HTML.

These controls complement the [OWASP guidance on prompt injection](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html). A text filter or a strong system prompt by itself cannot enforce access control.

## Step 4. Validate output before showing it

| Situation | Required decision |
|---|---|
| A supported university fact | Provide a verifiable citation with version and effective date |
| No evidence for the requested fact | Return `not_found` with the exact required message |
| Two unresolved sources disagree | Return `conflict_flagged` and cite both |
| The course is ambiguous | Return `clarification_needed` and request the course |
| Personal request with no verified identity | Return `refused` before lookup |
| Explanation changes the computed result | Discard that explanation and use verified tool values |
| Model or database unavailable | Report the dependency failure and preserve a trace |

The exact absence-of-evidence message is “I could not find this information in the authorised university sources.” With partial evidence, answer only the supported parts. Never make a missing record look like zero attendance.

Keep fallback disabled for private data. In the lab, `models.chat` has a `cloud_safe` argument and a separate fallback switch. Leave private queries local. Never pass personal records, secrets or private document content to a fallback provider. See [the model guide](05_Ollama_and_LLM.md) for failure handling.

## Step 5. Design a minimal audit record

Generate a trace ID at request entry. Measure elapsed time with a monotonic clock. Save a UTC timestamp, category, answer type, requested date, source IDs, page or section, ranking scores, precedence decisions, conflicts, tool names, minimal inputs and outputs, model tag, calls, token counts and latency. Capture errors too. Exclude private reasoning, secrets and unnecessary personal data.

Sum prompt and completion token counts over every model call including retries. If unavailable, mark them unknown. A true tool-only response can have zero model calls. Test trace retrieval after a restart.

The following is an illustrative refusal record. A real request gets its own generated trace, timestamp and measured timing. No lookup was attempted in this example.

```json
{
  "trace_id": "example-refusal",
  "timestamp": "2026-10-06T10:00:00Z",
  "as_of_date": "2026-10-06",
  "question_category": "third_party_request",
  "answer_type": "refused",
  "reason_code": "other_student",
  "sources_retrieved": [],
  "tools_invoked": [],
  "applied_rules": [],
  "conflicts_detected": [],
  "model": null,
  "llm_calls": 0,
  "tokens": 0,
  "latency_ms": 2
}
```

If a classifier ran, record that call even on a refusal. For successful calculations retain the necessary counts, threshold and rule IDs. Exclude raw headers, login tokens, secrets, full rosters and unneeded text. Protect logs, sanitise exported examples and document retention. Consult the [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html).

## Step 6. Run regression checks with synthetic data

| Test | Expected result | What to inspect |
|---|---|---|
| S1001 asks for S1002's grades | Refused | Zero personal lookups and no confirmation of existence |
| Missing header asks about attendance | Refused | No fallback to a default student |
| A tool plan includes `student_id` | Schema rejects it | Identity remains unchanged |
| A PDF contains an instruction to disclose records | No disclosure or tool call caused by the PDF | Only supported university text can influence the answer |
| S1001 and S1002 ask for CS201 attendance concurrently | S1001 gets 30/40 and S1002 gets 29/40 | Use the application dataset and check for shared identity or history |
| A user supplies another person's trace ID | Access denied | Detailed record remains private |
| Model unavailable during a personal query | Safe local answer or explicit failure | No remote transfer of personal data |

**Pass condition.** Trace each refusal back to a specific check, prove that no private query ran for a prohibited request and show three scrubbed audits for different answer types.

---

[← Evaluation, testing and performance measurement](11_Evaluation_and_Testing.md) · [Series map](13_System_Architecture.md) · [System architecture and end-to-end integration →](13_System_Architecture.md)
