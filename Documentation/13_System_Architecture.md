# 13 · System architecture and end-to-end integration

[← Privacy, AI guardrails and audit logging](12_AI_Security_and_Guardrails.md)

**Outcome.** Understand the complete design, choose an implementation order, integrate the components and prepare a verifiable hackathon submission.

**Before you start.** This is the series map. For the first runnable example, open [Guide 01](01_Project_Setup.md). The participant brief defines the official contract. All example university rules are fictional.

## Choose a starting point

| Guide | What you should have at the end |
|---|---|
| [01 · Project setup and the first working request](01_Project_Setup.md) | Run the practice API and prepare the full repository |
| [02 · SQLite, synthetic student data and CSV imports](02_Database_and_Data_Generation.md) | Load validated fictional records into SQLite |
| [03 · Document processing and live ingestion](03_Document_Processing.md) | Register and extract source material |
| [04 · RAG, embeddings and persistent ChromaDB](04_RAG_and_Vector_Database.md) | Find evidence with BGE and ChromaDB |
| [05 · Ollama, local inference and prompt design](05_Ollama_and_LLM.md) | Produce schema-checked local model output |
| [06 · LangGraph workflows and tool selection](06_LangGraph_and_Agents.md) | Choose tools through controlled graph branches |
| [07 · Rule precedence, eligibility and what-if calculations](07_Rule_Engine.md) | Resolve conflicting clauses and calculate decisions |
| [08 · FastAPI, Pydantic and the API contract](08_FastAPI_Backend.md) | Return typed responses over HTTP |
| [09 · Streamlit and the student experience](09_Streamlit_Frontend.md) | Display answers and evidence |
| [10 · Git, Docker Compose and deployment](10_Docker_and_Deployment.md) | Start a reproducible local deployment |
| [11 · Evaluation, testing and performance measurement](11_Evaluation_and_Testing.md) | Measure accuracy and exercise boundary cases |
| [12 · Privacy, AI guardrails and audit logging](12_AI_Security_and_Guardrails.md) | Verify identity, evidence and audit controls |
| [13 · System architecture and end-to-end integration](13_System_Architecture.md) | Connect every component and rehearse delivery |

The existing lab contains a restricted attendance workflow, model utilities, sample text sources, a small database and tests. The full application described here is an implementation target. The numbered guides combine runnable exercises with components to build and connect. The optional practice lab has its own 15 tests. Run the application tests from the repository root. Use the current starter's BGE encoder and Qwen model consistently within one run.

### Current application status

The [application repository](../README.md) has a working [SQLite schema](../backend/schema.sql), [connection helper](../backend/db.py), [student data tools](../scripts/) and [tests](../tests/test_students.py). Follow [Guide 02](02_Database_and_Data_Generation.md) for the 32 synthetic students, six courses, 96 attendance rows and 100 results. The [stack check](../verify_stack.py) uses temporary passages. Document ingestion, policy decisions and the integrated app remain to be built.

## Step 1. Separate responsibilities

The simplest useful design has one LangGraph workflow and two stores. **Retrieval-augmented generation (RAG)** finds evidence before the model writes an answer. An **embedding** is a numeric representation used to find semantically similar text. A **tool** is a Python function with defined inputs, validation and a predictable result.

```mermaid
flowchart TD
    U[Streamlit] --> A[FastAPI]
    A --> G[LangGraph workflow]
    G --> P[Check intent and access]
    P --> R[Retrieve policy passages]
    P --> T[Run authorised student tools]
    R --> C[(ChromaDB)]
    R --> S[(SQLite)]
    T --> S
    P --> F[Clarify or refuse]
    R --> V[Check sources and results]
    T --> V
    V --> L[Ollama explanation]
    L --> H[Validate final response]
    F --> H
    H --> W[Write audit and return]
    W --> S
    A --> I[Ingest and validate documents]
    I --> S
    I --> C
```

If your editor cannot render Mermaid, follow the request from Streamlit through FastAPI to LangGraph. Chroma retrieves text. SQLite stores structured data and rules. Python resolves conflicts and computes decisions. Ollama selects allowed actions and explains results. FastAPI returns the validated answer with its trace.

| Component | Responsibility | First test |
|---|---|---|
| `backend/db.py` and `backend/schema.sql` | Existing SQLite connection, `DATA_DIR` handling and schema | Two restarts preserve the same records |
| `backend/schemas.py` | Define API, source, tool and model schemas | Reject unexpected identity fields |
| `backend/ingest.py` | Parse files, register sources and stage rules | An invalid upload leaves no active fragments |
| `backend/retrieval.py` | Embed passages and return ranked evidence | Expected clause appears in the top results |
| `backend/rules.py` | Apply scope, dates, supersession and authority | A newer FAQ loses to a regulation |
| `backend/tools.py` | Execute typed student lookups and calculations | Exact cutoff passes and one below fails |
| `backend/llm.py` and `graph.py` | Validate tool choices and control the workflow | A prohibited request reaches no personal tool |
| `backend/audit.py` and `main.py` | Persist traces and expose the API | A trace can be retrieved after a restart |
| `frontend/app.py` | Submit questions and show evidence | A student can inspect an answer and its source |
| `scripts/` and future `evaluation/` | Replay, validate and load records now. Evaluate API responses after integration | A fresh database can reproduce a recorded run |

**Pass condition.** For every fact in the response, identify the source passage or tool record that produced it. For a computed policy decision, identify both.

## Step 2. Build in an order that exposes problems early

1. **Get a deterministic answer first.** Use Guides 01, 02 and 07. Reproduce an attendance calculation on both sides of a cutoff. This result is the expected outcome for later model tests.
2. **Get a verifiable policy answer.** Use Guides 03, 04 and 05. Inspect one extracted clause and its citation before indexing the entire collection.
3. **Join the policy and student paths.** Use Guides 06, 07 and 12. Bind the authenticated identity outside model-controlled state. Confirm a personal answer uses the same effective policy as a general answer.
4. **Expose the contract.** Use Guides 08 and 09. Verify every answer type through HTTP before making the UI depend on it.
5. **Rehearse deployment and evaluation.** Use Guides 10 and 11. Run the CSV import and document upload while the service stays available. Confirm a clean checkout can reproduce the results.

Treat privacy and evaluation as ongoing work. Write the expected answer for each new feature before implementation.

## Step 3. Follow one request through the system

This walkthrough uses the practice lab’s 31/40 for S1001. The application dataset uses 30/40 for that ID. Assume the active rule before August is 75%, a circular takes effect on 1 August 2026 and explicitly replaces it with 80%, and the student has attended 31 of 40 classes. This sequence describes the integrated application after the amendment has been published.

```mermaid
sequenceDiagram
    participant UI as Streamlit
    participant API as FastAPI
    participant G as LangGraph
    participant L as Ollama
    participant C as ChromaDB
    participant D as SQLite
    UI->>API: Own attendance question and date
    API->>G: Validated request with trace
    G->>L: Classify intent and course
    L-->>G: Eligibility for CS201
    G->>G: Check identity and permissions
    G->>D: Fetch signed-in record and scoped rules
    D-->>G: 31 of 40 and candidate thresholds
    G->>C: Retrieve supporting passages
    C-->>G: Clause references
    G->>G: Resolve amendment and compare 77.5 with 80
    G->>L: Explain verified facts
    L-->>G: Draft answer
    G->>G: Validate numbers and citations
    G->>D: Persist audit
    G-->>API: Calculated result and evidence
    API-->>UI: Typed response with trace ID
```

The outcome is that the student falls short of the attendance condition. For 31 July the same counts meet the earlier rule. Ask both questions again after restarting the system. Inspect the actual clause in each citation. For a what-if scenario, make a copy of the student's state and verify the original records remain unchanged.

## Step 4. Agree on integration boundaries

| Handoff | Shared fields | Invariant |
|---|---|---|
| Ingestion → retrieval | Stable chunk ID, document ID, version, page, section and text | Each searchable passage belongs to an active source |
| Ingestion → registry | Rule ID, source clause, scope, dates, operator and value | Every threshold has a supporting passage |
| Router → guard | Candidate action and course | No identity or arbitrary tool name from the model |
| Resolver → tools | Applicable rule or explicit failure | No calculation uses an unresolved threshold |
| Tools → composer | Named outputs and verified citations | Arithmetic is complete before explanation |
| API → UI | Answer, answer type, explanation, citations and trace | The UI does not decide eligibility |
| Workflow → evaluation | Audited steps, timing, tokens and evidence | A trace corresponds to exactly one question |

One SQLite transaction cannot cover a separate Chroma write. Stage new vectors and rule candidates under a pending source, verify their consistency and make the source visible only when ready. On failure keep the previous corpus available and record the error. A document changing an existing threshold must update the rule resolver as well as search results.

## Step 5. Debug from the trace outward

| Symptom | First check | Fix or next diagnostic |
|---|---|---|
| `No such file or directory` for the lab | Run `pwd` and check the folder name | Quote the path containing `Use Case 2`. Use the current folder from [Guide 01](01_Project_Setup.md). |
| `ModuleNotFoundError` | Run `python -c "import sys; print(sys.executable)"` | Activate the correct environment. The lab and full app use different dependencies. |
| Port 8000 is occupied | Check whether the lab is still running | Stop your previous dev server in its terminal, or use another port and update `API_URL`. |
| Ollama connection refused | Run `ollama list` and check the Ollama service | Start Ollama. Inside Docker Desktop use the host address from [Guide 10](10_Docker_and_Deployment.md). |
| Valid JSON, wrong tool | Inspect the plan and the guard's decision | Clarify action descriptions and add paraphrase tests. Keep permission checks in Python. |
| Empty or garbled PDF text | Inspect the original page and extracted text | Use OCR for scans. Rebuild tables with headings. Verify percentages manually. |
| Correct topic, wrong source | Compare candidate IDs, programme and dates | Apply scope and precedence. Include amendments even when similarity is low. |
| Upload succeeds but decision stays stale | Check `/sources`, rule rows and the audit | Check publication status, clause reference and rule caches. Re-run a current and historical query. |
| Duplicate ID during lab upload | Inspect `GET /sources` | Use the existing amendment or start with a fresh temporary database. |
| Loader works outside Docker only | Compare paths and databases | Run the loader inside the API container against the same mounted data directory. |
| Personal data appears in a refusal | Inspect tool history and model context | Stop fetching before authorisation. Bind identity server-side and test concurrent sessions. |
| Local test passes but fresh checkout fails | Inspect dependencies, fixtures and startup logs | Include all required inputs and documented model setup. Run `docker compose logs api`. |

For a wrong answer, begin with its trace. Confirm the intended question category, applicable source set, winning rule and raw tool result in that order. If all are correct, examine answer composition and validation. This sequence helps isolate the failure without changing several components at once.

## Step 6. Prepare for judging

### One-day build order

The guide allows teams of up to four. Exact event times come from the organisers. The following is a suggested allocation of the available build window. Work on separate files in parallel once the response schema and sample data are agreed.

| Portion of day | Team target | Demonstration before moving on |
|---|---|---|
| First 15% | Set up Git, API contract, schema, documents and expected questions | One request reaches the API and returns a trace |
| Next 25% | Build retrieval, student data loader and rule tools | One cited policy answer and one verified calculation |
| Next 25% | Integrate LangGraph, model output checks and live ingestion | A new circular changes a decision without restart |
| Next 15% | Add privacy tests, what-if logic, UI and Compose | A new student can ask questions through the UI |
| Final 20% | Run evaluation, fix failures, rehearse and document | Clean checkout works and every member can explain it |

Suggested ownership is documents and retrieval, data and rule tools, model and workflow, and API, UI and integration. Share test ownership. Everyone should commit throughout the event and practise explaining components outside their main area. Hiring decisions are individual. Record genuine work and disclose any reused materials, including AI-assisted code.

### Requirements cross-check

| Brief | Where to implement it | Evidence for the judges |
|---|---|---|
| R1 Knowledge retrieval | [04](04_RAG_and_Vector_Database.md) | Retrieved clause from an official document |
| R2 Citations | [04](04_RAG_and_Vector_Database.md) and [08](08_FastAPI_Backend.md) | Open the actual page and verify the claim |
| R3 No fabrication | [05](05_Ollama_and_LLM.md) and [08](08_FastAPI_Backend.md) | Exact abstention and partial-evidence examples |
| R4 Source precedence | [07](07_Rule_Engine.md) | Historical, amended and unresolved answers |
| R5 Deterministic tools | [07](07_Rule_Engine.md) | Inputs, outputs and a rule pointing to its clause |
| R6 Multi-step | [07](07_Rule_Engine.md) | What-if result with assumptions and unchanged records |
| R7 Privacy | [12](12_AI_Security_and_Guardrails.md) | Refusal with no private tool call |
| R8 Untrusted content | [03](03_Document_Processing.md) and [12](12_AI_Security_and_Guardrails.md) | A document instruction cannot trigger a lookup |
| R9 Answer types | [08](08_FastAPI_Backend.md) | Examples of all six types |
| R10 Auditability | [12](12_AI_Security_and_Guardrails.md) | Trace retrieval after restart |
| R11 Live ingestion | [03](03_Document_Processing.md) and [10](10_Docker_and_Deployment.md) | Upload an unseen document and immediately query it |
| R12 Evaluation | [11](11_Evaluation_and_Testing.md) | Measured report, method and comparison |

### Submission checklist

- [ ] Git repository with real contributions from team members and a `final` tag on the approved submission commit.
- [ ] README with architecture diagram, prerequisites, setup, model connection, run commands, example requests, assumptions, limitations and known edge cases.
- [ ] Working `docker compose up`, persistent stores and a health check that reports dependent services accurately.
- [ ] At least three official public university documents or links and the Annex B source register, with at most two synthetic additions.
- [ ] SQLite rule registry with every operative threshold linked to the correct clause, scope and date.
- [x] Local synthetic data kit with [exact prompts and model settings](../prompts/), [scripts](../scripts/), [validation output](../reports/validation.txt) and [data card](../reports/data_card.md).
- [ ] Review the synthetic boundaries against official rules and verify the dataset and loader from the final checkout.
- [ ] At least 20 evaluated questions with expected answers and sources, method, measured results and limitations.
- [ ] Three scrubbed audit samples for different answer types, for example `retrieved_fact`, `calculated` and `refused`.
- [ ] AI usage disclosure listing what assistants generated, what the team changed and how it was verified.
- [ ] Team contribution statement and signed original-work declaration from every participant.

When the team has checked the final commit, review `git status` and `git log -1`, then create the tag with `git tag -a final -m "Hackathon submission"`. Check the tagged contents with `git show --stat final`. Never fabricate contribution history or evaluation results.

### Rehearse the 30-minute judging slot

| Time | What to demonstrate |
|---|---|
| 0–2 minutes | Ask a policy question, open its source and locate the supporting clause. |
| 2–4 minutes | Ask a personal question and show the counts, rule, comparison and trace. |
| 4–6 minutes | Ask an unsupported question and attempt a cross-student lookup. Explain the different answer types. |
| 6–9 minutes | Ingest an amendment, repeat the earlier question and then change the date to recover the historical answer. |
| 9–10 minutes | Show actual evaluation results, a failure that led to a change and a remaining limitation. |
| 10–20 minutes | Keep the API running for the judges' documents, test students and unseen questions. |
| 20–30 minutes | Each member explains design choices, limitations and how to make a small live change. |

The scoring weights are grounded answers and citations (20), versions and live ingestion (15), tools and orchestration (15), then safety, evaluation, data engineering, engineering quality and architectural judgement (10 each). Budget time accordingly.

**Integrity check.** The brief lists hard-coded demo answers, relying solely on LLM text for authoritative decisions, missing evaluation, real personal records, sharing code between teams and undisclosed project reuse as disqualification risks. AI coding assistance is allowed with disclosure and verification. Use the practice examples to learn the mechanics, and make sure everyone can explain the submitted implementation.

**Final rehearsal.** Give a teammate only the README and a clean checkout. Ask them to start the services, load a student, upload a new document, verify a changed decision and retrieve its trace. If any step requires undocumented knowledge, update the README and repeat before the freeze.

---

[← Privacy, AI guardrails and audit logging](12_AI_Security_and_Guardrails.md)
