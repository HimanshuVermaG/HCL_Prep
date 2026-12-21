# HCL_Prep
HCL Hackathon Preparation

[Documentation overview](Documentation/Overview.md) · [SQLite setup and import](Documentation/02_Database_and_Data_Generation.md) · [Data card](reports/data_card.md)

The assistant targets Delhi Technological University (DTU). The synthetic dataset
covers 32 fictional students in B.Tech CSE (2023 and 2024 entrants) and M.Tech CSE
(2024 and 2025 entrants), six courses, 96 attendance records and 100 exam attempts.
The guides distinguish implemented components from planned application features.

## Local setup

This repository contains a setup check for the university student assistant.
It uses two fictional passages to test embeddings, persistent search, workflow
execution and UI rendering.

From the repository root, create a Python 3.12 environment with [uv](https://docs.astral.sh/uv/).

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
uv pip check
```

Download the public BGE Small model once while connected to the internet.
The model stays in the local Hugging Face cache.

```bash
python -c 'from sentence_transformers import SentenceTransformer; SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")'
```

## Verify the setup

Run the check offline with the environment active.

```bash
python verify_stack.py
```

A successful run reopens two ChromaDB records after the writer process exits,
retrieves the attendance passage through LangGraph and renders it in a Streamlit
test session. The temporary database is removed when the check finishes.

## Optional host services

For local language model development, launch Ollama and run the following.

```bash
ollama pull qwen2.5:3b-instruct
ollama run qwen2.5:3b-instruct "Reply with the word ready."
```

For container development, start Docker Desktop and check the engine with
`docker info` and Compose with `docker compose version`. The offline Python
check runs independently of these services.

## SQLite and synthetic students

Use Python 3.12 with the environment above. The [data card](reports/data_card.md)
describes the local Qwen generation, assumptions and examples. The four
[Annex C CSVs](data/synthetic/) are ready to load. No model or internet access
is needed for validation, loading or tests.

Run from the repository root. Run the last command once per fresh database.

```bash
python scripts/validate_students.py --dir data/synthetic
python -m unittest -v
python scripts/load_students.py --dir data/synthetic --synthetic
```

The loader creates `data/university.sqlite` from [the schema](backend/schema.sql)
and inserts the entire batch in one transaction. Set `DATA_DIR` in the shell
to change the runtime directory for both the loader and `backend.db.connect()`.
The loader's `--db PATH` takes precedence for one import. The source CSVs
stay in the directory supplied with `--dir`. Keep the SQLite file local. Use `backend.db.connect()`
for every application connection so foreign keys are enforced.

### Judge imports

```bash
python scripts/load_students.py --dir data/test_students/
```

Place judge files in the Git-ignored directory `data/test_students/`.
The loader reads any provided `students.csv`, `courses.csv`, `attendance.csv`
and `results.csv` with the same headers as the examples. Existing students and
courses can be referenced without resending them. Duplicate primary keys
reject the entire import. Reserved S9000–S9999 and JDG codes are accepted here.
Judge imports check structure, keys, programme matches, ranges and sums.
They preserve the supplied outcomes without applying synthetic thresholds.
Only the bundled directory or explicit `--synthetic` mode runs the complete
fixture checks. Use a fresh database for that mode.

The import never writes policy rules. The empty `sources` and `rule_registry`
tables are reserved for official document ingestion. The test assumptions
in `data/synthetic_scenarios.json` must stay separate from eligibility logic.

### Reproduce the data

Replay the saved Qwen responses offline into a separate folder.

```bash
python scripts/generate_students.py --replay --out data/replay
python scripts/validate_students.py --dir data/replay
```

To generate a new cohort with local Ollama, use new output and records
directories. Each request includes a JSON schema. Exact prompts and model
responses are saved for inspection. Fresh inference can vary.

```bash
python scripts/generate_students.py --records prompts/new-run --out data/new-run
python scripts/validate_students.py --dir data/new-run
```
