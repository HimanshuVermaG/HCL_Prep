# Synthetic student data · Annex E

**Purpose.** Test student lookups, threshold comparisons, backlogs and supplementary attempts with fictional data. No real student records were supplied. The [scenario file](../data/synthetic_scenarios.json) defines test assumptions only. The rule registry remains empty until official clauses are available.

**Generation.** Local Ollama, `qwen2.5:3b-instruct` (digest prefix `357c53fb659c`). Seven calls total. [Three early attempts](../prompts/rejected/) at temperature 0.65 returned single-word names. A two-word JSON Schema pattern and example fixed the format. Four calls at 0.78 produced eight accepted profiles each. [Exact requests, seeds, model digests and responses](../prompts/) support offline replay.

**Processing.** Pydantic checked the structure. Qwen proposed names, CGPAs and three sets of attendance and marks per student. It missed planned cases, including 29/40 for S1002. [Python](../scripts/generate_students.py) assigned keys and courses, edited two ambiguous names, bounded values and set test cases. It calculated totals, outcomes and unresolved course counts. Supplementary passes clear earlier failures. An absence or detention preserves internal marks and adds no external marks.

**Distribution.** Each B.Tech CSE and ECE admission cohort (2023 and 2024) has 8 students, 32 total. Six courses, 96 attendance rows and 100 exam attempts. Attendance spans 62.5–97.5% (mean 87.73%). CGPA spans 4.52–7.92 (mean 6.44). Regular outcomes include 68 passes (40–94), 16 failures (31–39), 4 absences and 8 detentions. Four supplementary passes scored 57–83.

| Check | Example |
|---|---|
| Exact attendance and pass marks | S1001 · CS201 · 30/40 classes and 40/100 marks |
| One class short | S1002 · CS201 · 29/40 |
| One mark short | S1003 · CS201 · 39/100 |
| Absent and detained | S1004 absent, S1005 detained · CS201 |
| Two backlogs | S1006 · CS201 and CS202 |
| Placement boundary | S1007 · 7.00 CGPA |
| Cleared backlog | S1008 · CS201 · 31 in May, 83 in July |

**Checks and limits.** [Validation](validation.txt) found zero violations across schema, keys, ranges, grades, backlogs and coverage. The sample overrepresents edge cases, repeats surnames and covers only semester four results. CGPA is an independent snapshot. The assumed 75% attendance, 40/100 pass mark and 7.00 placement cutoff must be reconciled with the university's documents before policy evaluation.
