# 07 · Rule precedence, eligibility and what-if calculations

[← LangGraph workflows and tool selection](06_LangGraph_and_Agents.md) · [Series map](13_System_Architecture.md) · [FastAPI, Pydantic and the API contract →](08_FastAPI_Backend.md)

**Outcome.** Decide which policy applies on a given date and calculate eligibility without relying on LLM arithmetic.

**Before you start.** Read Annex A and the SQLite registry in [Guide 02](02_Database_and_Data_Generation.md). Use the lab documents to test precedence before adding actual regulations.

## Step 1. Convert a cited clause into a structured rule

Suppose the fictional source states “Minimum attendance for exam entry is 75%.” For an inclusive threshold, extract the following record and verify it against the clause. The registry stores `75` as text and the operator separately.

```json
{
  "rule_id": "LAB-REG#7.2",
  "description": "Minimum attendance for exam entry",
  "parameter": "min_attendance_pct",
  "operator": ">=",
  "value": "75",
  "scope_programmes": "ALL",
  "scope_batches": "ALL",
  "effective_from": "2024-07-01",
  "effective_to": "",
  "source_doc_id": "LAB-REG",
  "source_section": "7.2"
}
```

Store an additional evidence link for the chunk, exact quote, page, units and validation outcome. Require a known parameter, recognised operator, supported unit, valid range and matching quote. Distinguish “more than 75%” from “at least 75%”. Handle multiple conditions independently. A sentence about condonation or an exception may change what the general cutoff means.

For unseen documents, use patterns for frequently encountered language and structured model extraction for varied wording. Verify the model's proposed number, comparison, subject and exceptions against the source. Reject unsupported extractions. If a relevant amendment is unclear, surface that uncertainty and withhold the affected eligibility decision until the conflict or missing information is resolved. Never silently continue applying a displaced threshold.

## Step 2. Resolve applicability before comparing numbers

| Level | Source | Treatment |
|---|---|---|
| 1 | Statute, ordinance, academic regulation | Highest ordinary authority |
| 2 | Authorised official circular or notification | Can explicitly replace a clause |
| 3 | Department notice | Lower authority |
| 4 | Handbook or FAQ | Lower authority than official rules |
| 5 | Unofficial content | Informational only, never overrides policy |

Implement `resolve_rule(parameter, programme, batch_year, as_of_date)`. Return a selected rule or a typed failure, candidates considered, excluded reasons and any upcoming changes.

1. **Applicability.** Filter by subject, programme, batch and inclusive validity dates. Interpret `2023+` as admission year 2023 or later. Keep upcoming documents separate. If the student context is missing and different scopes give different answers, ask for the needed scope.
2. **Explicit supersession.** Apply only valid level 1 or 2 replacements. Honour exact clause references. An amendment replacing `7.2` must leave `7.3` untouched. Check for cycles or missing references and record uncertainty.
3. **Authority.** Of the remaining applicable documents, prefer the smallest authority number. Exclude level 5 from binding decisions.
4. **Recency.** Among equally authoritative candidates use the latest `effective_from`. Do not break ties using download date, upload order or vector similarity.
5. **Unresolved conflict.** If top candidates still disagree, return `conflict_flagged`, cite both and direct the student to the issuing office. Two identical rules may corroborate each other.

A useful first SQL filter for the registry is below. Normalise dates to YYYY-MM-DD before saving. Follow the query with scope and precedence checks.

```sql
SELECT r.*, s.metadata
FROM rule_registry AS r
JOIN sources AS s ON s.doc_id = r.source_doc_id
WHERE r.parameter = :parameter
  AND r.effective_from <= :day
  AND (NULLIF(r.effective_to, '') IS NULL OR r.effective_to >= :day)
```

Retrieve **all applicable rules for the relevant parameter**. A superseding circular might not appear in a semantic top-three search. The policy-answer path and the decision tool must use the same resolver.

Keep a reason for every removal. A useful decision record includes the request date, subject, matching IDs, excluded IDs with reasons, winning clause, any upcoming change and the final threshold. A supersession applies only where both its target and replacement relate to the current question.

| Fictional test | Expected result | Reason |
|---|---|---|
| Original rule 75%, new circular 80%, date 31 July 2026 | 75% | Circular starts the next day |
| Same documents on 1 August 2026 | 80% | Explicit replacement is effective |
| Newer handbook says 65% | 80% | Lower authority cannot displace the operative clause |
| Circular applies only to 2024 entrants, student entered 2023 | 75% | Amendment outside scope |
| Two equal active rules with the same effective date disagree | No single verdict | Return both citations and flag the conflict |
| No applicable source | Insufficient evidence | Never invent a default percentage |

The first two scenarios are available in the practice module (`student-assistant-lab/lab.py`). The scoped scenario requires extending its `ALL`-only logic. Keep batch parsing explicit. Interpret a lone year as equality and a year ending in `+` as a lower bound. Validate unsupported ranges during ingestion rather than guessing.

## Step 3. Compute a typed result

Read `X-Student-Id` once from the request context. Validate the format. Bind that identity inside the tool executor. Allow the model to suggest a course code and operation, never a student ID or arbitrary SQL. Personal requests without identity and requests for someone else's information must stop before a lookup. For a real deployment, a trusted login service must supply the header and strip untrusted replacements. Keep the practice lab local and synthetic.

### Calculate attendance without rounding the decision

A component example for `backend/tools.py` follows. It accepts an already authorised identity and a rule validated by the resolver. It handles minimum attendance operators. Add other operators explicitly for other rule types.

```python
from decimal import Decimal
from operator import ge, gt

def attendance_decision(db, *, student_id, course_code, rule):
    if not student_id:
        raise PermissionError("Identity required")
    row = db.execute(
        "SELECT classes_attended, classes_held FROM attendance "
        "WHERE student_id = ? AND course_code = ?",
        (student_id, course_code),
    ).fetchone()
    if row is None:
        return None
    attended, held = row
    if held <= 0 or not 0 <= attended <= held:
        raise ValueError("Invalid attendance counts")
    if rule["parameter"] != "min_attendance_pct":
        raise ValueError("Wrong rule type")
    compare = {">=": ge, ">": gt}.get(rule["operator"])
    cutoff = Decimal(rule["value"])
    if compare is None or not cutoff.is_finite() or not 0 <= cutoff <= 100:
        raise ValueError("Invalid attendance threshold")
    return {
        "classes_attended": attended,
        "classes_held": held,
        "attendance_pct": round(100 * attended / held, 2),
        "meets_requirement": compare(100 * attended, cutoff * held),
        "rule_id": rule["rule_id"],
    }
```

To answer “What is my attendance?”, call a simpler lookup and percentage tool with no minimum required. Use tool output as provenance for raw records. Cite applicable university clauses whenever making policy claims. Do not invent a policy reference for a database value.

| Example under an inclusive 75% rule | Expected behaviour |
|---|---|
| 30 of 40 classes | Exactly at cutoff, passes |
| 29 of 40 classes | 72.5%, fails |
| No matching attendance row | Report missing evidence, never assume zero |
| Zero classes held | Flag invalid data and avoid division |
| Other exam conditions unknown | Explain the attendance outcome and state which other conditions remain unverified |

## Step 4. Test a real boundary using SQLite

The [application fixtures](../data/synthetic/attendance.csv) already include S1001 at 30/40 and S1002 at 29/40 for CS201. Run `python -m unittest -v tests.test_students.StudentTests.test_fixture_boundaries_and_attempts` to confirm the inputs. The rule registry starts empty. Only the isolated test below supplies a fictional rule.

Save the function above as `backend/tools.py`. Put this example in `tests/test_attendance.py` and run `python -m pytest -q tests/test_attendance.py` in the full project.

```python
import sqlite3
from contextlib import closing
from backend.tools import attendance_decision

def test_attendance_boundaries():
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE attendance(student_id, course_code, classes_held, classes_attended)")
        db.execute("INSERT INTO attendance VALUES ('S1001','CS201',40,30)")
        rule = dict(parameter="min_attendance_pct", operator=">=", value="75", rule_id="test")
        for attended, expected in ((29, False), (30, True), (31, True)):
            db.execute("UPDATE attendance SET classes_attended=?", (attended,))
            result = attendance_decision(db, student_id="S1001", course_code="CS201", rule=rule)
            assert result["meets_requirement"] is expected
        assert attendance_decision(db, student_id="S1002", course_code="CS201", rule=rule) is None
```

Values inside the test are fixtures. Deployed tools must take their rule from the resolver. For a threshold of 75% and 30 out of 40, replacing `>=` with `>` must change the answer. Add an explicit test for that distinction.

## Step 5. Answer “how many more classes?” correctly

If the student attends every future class, both the numerator and denominator grow. For `A` attended, `H` held and minimum percentage `p`, solve `100(A + x) ≥ p(H + x)`. For `0 ≤ p < 100`, use `max(0, ceil((pH − 100A)/(100 − p)))`. Compute in decimal arithmetic, then verify the result and one fewer class.

Example with 31 out of 40 and an 80% rule. Four more gives 35/44 or 79.55%. Five gives 36/45 or 80%. The minimum is five. With a 100% cutoff and any past absence, no finite number of extra attended classes can restore exactly 100%. Explain that the timetable may cap the classes available. For a strict greater-than rule use the strict inequality explicitly.

## Step 6. Extend the same controls to placement scenarios

Use S1006 for a two-backlog scenario and S1008 for a completed retake. In [results.csv](../data/synthetic/results.csv), S1008 receives 31 in May 2025 and 83 in July for CS201. The snapshot shows zero active backlogs. Parse the session month before ordering attempts. Lexical ordering puts JUL before MAY. A historical request needs a reconstructed timeline or a clear statement that the snapshot cannot establish the earlier position. The synthetic 7.00 placement boundary is for tests only.

For “If I pass my Data Structures supplementary exam, will I qualify for placements?” use this sequence.

1. Resolve the signed-in student's course and relevant failed attempt. Ask for clarification if multiple sessions could apply.
2. Fetch the current backlog count, CGPA and any other required inputs. Read the supplementary exam and placement rules for the same programme and batch.
3. Create an in-memory copy of the relevant state. Assume that the specified course is passed and cleared only if the policy supports that interpretation. Deduct a backlog only when that specific unresolved course contributes to the count.
4. Evaluate every applicable placement condition. If GPA depends on a future mark, request the mark or show conditional results. Never assume a new CGPA without a documented formula and supporting credits.
5. Return the assumptions, current state, simulated result and relevant citations. Confirm the database rows are unchanged. If a condition is unknown, state which conclusion cannot be reached.

**Pass condition.** The same input and registry produce the same decision even with the LLM disabled. A hypothetical question leaves the student's actual records unchanged.

**Pass condition.** A level 2 amendment explicitly replacing 75% with 80% wins from its start date. A later level 4 FAQ claiming 65% cannot change the decision. Equally ranked, contradictory rules with no resolution produce two citations and no unsupported verdict.

---

[← LangGraph workflows and tool selection](06_LangGraph_and_Agents.md) · [Series map](13_System_Architecture.md) · [FastAPI, Pydantic and the API contract →](08_FastAPI_Backend.md)
