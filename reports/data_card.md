# Synthetic student data · Annex E

**Purpose.** Test student lookups, threshold comparisons, backlogs and supplementary attempts for a Delhi Technological University (DTU) assistant, using fictional students only. No real student records were supplied or used. The [scenario file](../data/synthetic_scenarios.json) defines test assumptions only. The rule registry stays empty until DTU's official clauses are ingested.

**Generation.** Local Ollama, `qwen2.5:3b-instruct` (digest prefix `357c53fb659c`), temperature 0.78, one JSON Schema per request. Nine calls in total, all recorded with [exact requests, seeds, model digests and responses](../prompts/) for offline replay.

| Batch | Cohort | Calls | Record |
|---|---|---|---|
| 1 | B.Tech CSE 2023 | 3 rejected at 0.65, 1 accepted | [rejected](../prompts/rejected/), [batch1](../prompts/batch1-attempt1.json) |
| 2 | B.Tech CSE 2024 | 1 accepted | [batch2](../prompts/batch2-attempt1.json) |
| 3 | M.Tech CSE 2024 | 1 accepted (2026-12-21) | [batch3](../prompts/batch3-attempt1.json) |
| 4 | M.Tech CSE 2025 | 1 accepted (2026-12-21) | [batch4](../prompts/batch4-attempt1.json) |

The first run used B.Tech ECE for batches 3 and 4. Those records are kept in [prompts/retired-btech-ece/](../prompts/retired-btech-ece/) and no longer feed the dataset. The generator reuses existing records and calls the model only for missing batches, so the B.Tech CSE rows are byte-for-byte unchanged.

**Schema enforcement.** Each request carried the Pydantic `Batch` schema as Ollama's `format`. Pydantic re-validated every response, including a two-word name pattern added after three early attempts returned single-word names. Up to three attempts per batch are allowed.

**Processing.** Qwen proposed names, CGPAs and three sets of attendance and marks per student. [Python](../scripts/generate_students.py) assigned IDs and courses, bounded values, forced the planned edge cases, and derived totals, outcomes and active backlogs. Supplementary passes clear earlier failures. An absence or detention keeps internal marks and adds no external marks. M.Tech results are semester 2 (`{year+1}-MAY`). B.Tech results are semester 4 (`{year+2}-MAY`). `current_semester` is an autumn 2026 snapshot capped at the programme length, so M.Tech 2024 entrants show semester 4.

**Distribution.** Four cohorts of 8 students: B.Tech CSE 2023 and 2024, M.Tech CSE 2024 and 2025, 32 in total. Six courses, 96 attendance rows and 100 exam attempts. Attendance spans 62.5–97.5% (mean 85.13%). CGPA spans 4.22–8.62 (mean 6.35). Regular outcomes include 68 passes (40–96), 16 failures (31–39), 4 absences and 8 detentions. Four supplementary passes scored 53–83.

| Edge case | B.Tech CSE example | M.Tech CSE example |
|---|---|---|
| Exactly at attendance cutoff, exactly at pass mark | S1001 · CS201 · 30/40 and 40/100 | S1017 · MCS201 · 30/40 and 40/100 |
| One class short | S1002 · CS201 · 29/40 | S1018 · MCS201 · 29/40 |
| One mark short | S1003 · CS201 · 39/100 | S1019 · MCS201 · 39/100 |
| Absent, detained | S1004, S1005 · CS201 | S1020, S1021 · MCS201 |
| Two active backlogs | S1006 · CS201 and CS202 | S1022 · MCS201 and MCS202 |
| Placement boundary CGPA 7.00 | S1007 | S1023 |
| Backlog cleared by supplementary | S1008 · CS201 · 31 in May, 83 in July | S1024 · MCS201 · 36 in May, 53 in July |

**Validation.** [The validator](../scripts/validate_students.py) found zero violations across schema, keys, ranges, component sums, grades, backlogs, supplementary histories, coverage and SQLite integrity. Output: [validation.txt](validation.txt).

**What the LLM got wrong.** Single-word names in the first three calls. Missed planned values, for example 37 attended classes where 29 was required, so Python sets every edge case. In the M.Tech batches, two garbled given names ("Johk", "Kolv") were corrected to Jonah and Kolya, one surname ignored the requested initial (Kornin), and one name nearly copied the prompt's example (Nora Velden).

**Known limitations.** The sample overrepresents edge cases and repeats surnames. Each student has one semester of results, and CGPA is an independent snapshot. Programme labels, M.Tech course codes, course names and credits are illustrative and not taken from DTU's published scheme. The 75% attendance, 40/100 pass mark and 7.00 placement CGPA are test assumptions. Reconcile them with DTU's ordinances (PG pass and grading rules may differ) before evaluating policy answers.
