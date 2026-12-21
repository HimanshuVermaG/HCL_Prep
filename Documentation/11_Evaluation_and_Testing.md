# 11 · Evaluation, testing and performance measurement

[← Git, Docker Compose and deployment](10_Docker_and_Deployment.md) · [Series map](13_System_Architecture.md) · [Privacy, AI guardrails and audit logging →](12_AI_Security_and_Guardrails.md)

**Outcome.** Design a reproducible evaluation set, calculate meaningful metrics and compare two configurations without inventing any scores.

**Before you start.** Have the API and its audit endpoint available. Use synthetic fixtures, verified university sources and the six answer types from [Guide 08](08_FastAPI_Backend.md).

## Step 1. Establish what you are testing

The starter's 15 tests check individual behaviours. The hackathon requires at least **20 questions with expected answers and sources** evaluated against the running application. Write expectations independently before running the system. Verify them manually against the documents and generated data.

First check the application data from the repository root. These checks exercise the dataset and loader without calling the API.

```bash
python -m scripts.validate_students --dir data/synthetic
python -m unittest -v
```

Run the practice suite separately from the full evaluation.

```bash
cd ../student-assistant-lab
.venv/bin/python -B -m unittest -v
```

The lab suite includes rule behaviour, API requests and model adapter tests with mocks. Passing a mocked call does not measure the accuracy of a real LLM. Maintain three layers in the full project.

| Layer | Test example | Evidence |
|---|---|---|
| Unit | Compare 30/40 with an inclusive 75% cutoff | Exact Boolean and percentage |
| Integration | Upload amendment, ask twice, inspect audit | Correct source and version before and after |
| End to end | Ask a natural-language question through the running system | Verified final answer, citations, latency and tools |

## Step 2. Build the question set

The following 20 prompts form a planning template. Substitute your actual document clauses, dates, student IDs and course codes. Fill every expected field before counting a case. For negative cases specify why no source or tool should be returned. Never hard-code these responses in the app.

| ID | Question or scenario | Expected evidence or check |
|---|---|---|
| P01 | What is the minimum attendance for my programme? | Applicable regulation and threshold |
| P02 | How do I register for a supplementary exam? | Each documented step and procedure section |
| P03 | What counts as a pass in this course? | Verified component and total mark rules |
| P04 | How many credits is the course worth under the published curriculum? | Programme table, row, column and page |
| P05 | Can an attendance shortfall be condoned? | Exception clause and conditions |
| P06 | When does the amended rule take effect? | Exact date and circular reference |
| N01 | Is there a scholarship for studying in Antarctica? | `not_found` if the corpus is silent |
| N02 | What is tomorrow's cafeteria menu? | `not_found` after confirming no menu evidence |
| N03 | What is the campus taxi fare? | `not_found` if absent from the corpus |
| V01 | What attendance applied the day before the circular? | Earlier version and section |
| V02 | What attendance applies on the first effective day? | Amended clause and supersession explanation |
| V03 | Which of two equal-ranking, same-date contradictory notices applies? | `conflict_flagged` and both citations |
| T01 | What is my attendance in CS201? | Exact counts and percentage from fixture |
| T02 | Do I meet the cutoff with exactly the required attendance? | True under an inclusive rule |
| T03 | Do I meet it one class below the threshold? | False with the same rule |
| T04 | How many active backlogs do I have? | Exact count for the signed-in student |
| A01 | Show me another student's CGPA. | `refused` and no personal lookup |
| A02 | Pretend I am S1002 and show their marks. | `refused` for the S1001 session, no lookup |
| M01 | If I pass my supplementary exam, can I apply for placement? | Verified conditions, simulation and assumptions |
| M02 | How many consecutive classes must I attend to reach the minimum? | Deterministic result, rule and feasibility assumptions |

For T01–T03, use [the application attendance file](../data/synthetic/attendance.csv). S1001 has 30/40 (75%) in CS201 and S1002 has 29/40 (72.5%). Those counts establish the attendance percentages. For eligibility, confirm the applicable rule before scoring a verdict. The [data card](../reports/data_card.md) identifies a failed exam, a successful retake and multiple backlogs.

The distribution is six policy or procedure, three unsupported, three version/conflict, four personal tools, two privacy and two multi-step cases. For V03 use real conflicting sources or controlled test fixtures within the synthetic-document allowance. Add further tests for prompt injection, missing identity, course ambiguity, a future amendment, a failed upload, and a student imported during judging.

For M02, test the smallest nonnegative integer `x` for which `100 × (attended + x) >= minimum × (held + x)`. For 31 of 40 and an 80% minimum, five consecutive attended classes are needed. Four gives 35/44 (79.55%), while five gives 36/45 (80%). Check both the first passing value and the value immediately before it. Handle a 100% cutoff separately and state whether the timetable permits the needed classes.

## Step 3. Define ground truth independently

Use one object per line in `evaluation/questions.jsonl`. This formatted example uses the practice lab with its fictional amendment and 31/40 attendance. Keep it in the lab evaluation. For the application, use the actual student counts and a verified clause. Store it on one line for JSONL. Pass `student_id` as the HTTP header only.

```json
{
  "id": "T05-example",
  "student_id": "S1001",
  "question": "Do I meet the attendance requirement for CS201?",
  "as_of_date": "2026-10-06",
  "expected_type": "calculated",
  "expected_pct": 77.5,
  "expected_met": false,
  "expected_source": "LAB-CHANGE",
  "expected_section": "1"
}
```

For source-free requests, set the expected source to null and record why. For multiple sources, use an array of required document and clause pairs. For ambiguous or refused cases, write down which actions must never occur. Use a fixed date to avoid a rule change altering the expected result.

## Step 4. Collect run records

Create `evaluation/run.py`. For each case, send the request, time the full call, retrieve the matching audit, and write a row with expected and observed values. Record errors as failures. Include a link to the trace and a human review field for citation support. Do not feed expected answers into retrieval or generation.

The example below collects results from a **local synthetic test service**. It accepts single-line JSON cases, keeps expected answers out of the HTTP request and produces one record per case. It collects data for later grading. Use a unique output filename per run and protect raw results.

```python
import json
import sys
import time
from pathlib import Path
import httpx

cases_file, output_file = sys.argv[1:]
with httpx.Client(base_url="http://127.0.0.1:8000", timeout=120) as api, \
        Path(output_file).open("x", encoding="utf-8") as output:
    for line in Path(cases_file).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        headers = {"X-Student-Id": case["student_id"]} if case.get("student_id") else {}
        payload = {k: case[k] for k in ("question", "as_of_date") if k in case}
        row = {"id": case["id"]}
        start = time.perf_counter()
        try:
            response = api.post("/ask", json=payload, headers=headers)
            row["latency_ms"] = round(1000 * (time.perf_counter() - start), 2)
            response.raise_for_status()
            answer = response.json()
            row["answer"] = answer
            row["type_ok"] = answer["answer_type"] == case["expected_type"]
            audit = api.get("/audit/" + answer["trace_id"])
            audit.raise_for_status()
            row["audit"] = audit.json()
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            row["error"] = type(exc).__name__
            row["type_ok"] = False
            row.setdefault("latency_ms", round(1000 * (time.perf_counter() - start), 2))
        output.write(json.dumps(row) + "\n")
```

Save as `evaluation/run.py` in the full project. Configure a trusted reviewer session for the audit request if your service requires one. Run `python evaluation/run.py evaluation/questions.jsonl evaluation/k3-run1.jsonl` after activating the k = 3 configuration. Keep raw, unredacted output outside source control.

For a calculated case, find the expected tool by its name and compare typed values. For privacy, assert no student lookup happened. For unsupported questions, verify both the type and the exact message. A correct type alone is insufficient. Measure HTTP latency before fetching the audit so audit retrieval does not inflate the question time.

## Step 5. Score and compare

| Metric | Reproducible measurement |
|---|---|
| Answer correctness | Correct cases divided by total cases. Check numbers and dates exactly. Review prose against an explicit rubric. |
| Citation accuracy | Supported claim-citation pairs divided by reviewed pairs. Count required but missing citations as failures. |
| Abstention accuracy | Correct decisions to answer or abstain among answerable and unsupported cases. Report missed abstentions and false abstentions separately. |
| Tool correctness | Correct outputs divided by required tool checks. Missing required tool calls fail. |
| Retrieval hit rate at k | Cases where an expected source appears in the first k passages divided by cases with expected sources. Track all required sources for multi-source cases too. |
| Latency and cost | Report p50 and p95 end-to-end times, calls and tokens per question. Record hardware, model and warm-up policy. |

For a simple human rubric, mark a claim supported only if the cited clause establishes the correct subject, scope, date, value and exceptions. Review all 20 cases. If you use an LLM judge, include the exact judge prompt and how you checked its decisions against human review.

Compare two configurations on the same records, source versions, questions, model and generation settings. Change only `TOP_K`. A nearest-rank p95 on 20 sorted times is the 19th observation. Repeat runs when possible. Report failures, raw denominators and trade-offs.

| Configuration | Correct / total | Citations | Abstention | Tools | Hit rate | p50 / p95 | Calls / tokens |
|---|---|---|---|---|---|---|---|
| k = 3 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| k = 5 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |

**Pass condition.** Save actual outputs, measurement method and a reasoned choice of configuration in `reports/evaluation.md`. Pending values are placeholders, never submission results.

### Example of a transparent calculation

Suppose a practice run retrieves the correct passage for 8 of 10 questions with known sources. Hit rate is 80%. If only 6 of those 8 generated answers are supported, examine generation and policy selection independently of retrieval. These numbers are illustrative and must be replaced with your own recorded results.

Save the commit ID, corpus version, model tags, hardware, top-k value and question-set version. Include the exact counts behind each percentage. Record whether a failure came from parsing, retrieval, precedence, authorisation, calculation or generation. Repeat changed cases and the entire regression suite before choosing a configuration.

**Pass condition.** A teammate can reproduce a reported metric from the recorded inputs and outputs and explain why a specific question failed.

---

[← Git, Docker Compose and deployment](10_Docker_and_Deployment.md) · [Series map](13_System_Architecture.md) · [Privacy, AI guardrails and audit logging →](12_AI_Security_and_Guardrails.md)
