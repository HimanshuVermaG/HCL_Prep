# 01 · Project setup and the first working request

[Series map](13_System_Architecture.md) · [SQLite, synthetic student data and CSV imports →](02_Database_and_Data_Generation.md)

**Outcome.** Run a real attendance query, change the rule through an upload, and verify the application environment and inspect the generated dataset.

**Before you start.** Use Terminal on macOS. The lab uses Python 3.12, uv and the files in the parent folder. See the participant brief for required technology and submission rules.

**Fresh checkout.** Start with the [README](../README.md) and Step 3. Steps 1 and 2 use a separate, optional practice lab. The participant brief is distributed by the organisers.

## Step 1. Choose the right working folder

| Location | Purpose |
|---|---|
| `Documentation/` | These 13 guides. Read them here. |
| `student-assistant-lab/` | Existing practice code, examples and local virtual environment. Run the first two exercises here. |
| Repository root | Existing [HCL_Prep checkout](../README.md) with the student database and scripts. Run later examples here unless marked **Lab**. |

The practice folder has a working attendance API with a synthetic student, one course and two fictional documents. A separate model adapter (`student-assistant-lab/models.py`) provides local embeddings and chat. The current attendance route uses Python and a narrow question parser. The full application still needs PDF retrieval, source precedence, live ingestion, the question workflow, API and UI. The project already has LangGraph installed and a tested synthetic cohort.

When installing on a different computer, update the paths below. Check which programs your shell can see.

```bash
command -v uv
command -v git
command -v ollama
docker compose version
```

A missing model or Docker installation does not prevent the first in-memory calculation. See [uv installation](https://docs.astral.sh/uv/getting-started/installation/) for a missing environment manager.

### Run the lab locally

These optional commands start in the repository root and assume the separate practice lab is in a sibling folder. The lab and application use separate virtual environments and databases.

```bash
cd ../student-assistant-lab
.venv/bin/python -B lab.py
.venv/bin/python -B -m unittest -v
```

If the virtual environment is missing, create it with `uv venv --python 3.12` and install with `uv pip install --python .venv/bin/python -r requirements.txt`. Run the two commands again. Expect 15 passing tests. The in-memory script starts fresh each time.

| Student S1001 has attended 31 of 40 classes | Rule | Decision |
|---|---|---|
| Ask for 6 October 2026 before adding the circular | 75%, regulation `LAB-REG#7.2` | Meets the attendance condition |
| Ask for 6 October 2026 after adding the circular | 80%, circular `LAB-CHANGE#1` | Falls short |
| Ask for 31 July 2026 after adding the circular | 75%, regulation `LAB-REG#7.2` | Meets the attendance condition |

The records have not changed. The percentage is 77.5% in all three cases. Only the rule effective on the requested date changes. This answers one attendance condition. Full exam eligibility may include additional rules.

## Step 2. Test the running API

In **Terminal A**, start Uvicorn from the lab folder. The temporary folder keeps each practice run separate.

```bash
cd ../student-assistant-lab
export LAB_DB="$(mktemp -d)/demo.sqlite"
.venv/bin/python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Open [FastAPI's interactive documentation](http://127.0.0.1:8000/docs). In **Terminal B**, send the first request.

```bash
cd ../student-assistant-lab
ask_attendance() {
  curl -fsS http://127.0.0.1:8000/ask \
    -H "X-Student-Id: S1001" -H "Content-Type: application/json" \
    -d "{\"question\":\"Do I meet the attendance requirement for CS201?\",\"as_of_date\":\"$1\"}" \
    | .venv/bin/python -m json.tool
}
ask_attendance 2026-10-06
```

Upload the amendment from circular.txt (`student-assistant-lab/examples/circular.txt`) with its metadata (`student-assistant-lab/examples/circular.json`). Keep Terminal A running.

```bash
curl -fsS http://127.0.0.1:8000/ingest \
  -F 'file=@examples/circular.txt' -F 'metadata=<examples/circular.json'
ask_attendance 2026-10-06
ask_attendance 2026-07-31
curl -fsS http://127.0.0.1:8000/sources
curl -fsS http://127.0.0.1:8000/health
```

Copy a `trace_id` into the interactive `GET /audit/{trace_id}` form. Compare the rule applied, tool inputs and citation. Repeating the same upload returns HTTP 409 in the lab. A fresh start with a new `LAB_DB` resets the exercise. Stop Terminal A with Control-C before starting the full app on the same port.

**Read the implementation in this order.** Follow schema.sql (`student-assistant-lab/schema.sql`) → lab.py (`student-assistant-lab/lab.py`) → api.py (`student-assistant-lab/api.py`) → rule tests (`student-assistant-lab/test_lab.py`) and API tests (`student-assistant-lab/test_api.py`). Trace `ingest`, `resolve` and `check`. Change 31 to 30 and then 29 in a practice copy. Predict each result before running.

**Pass condition.** A live upload changes the applicable rule and the audit explains why. Removing the student header causes a refusal before a personal lookup.

## Step 3. Verify the existing application repository

Open the [application checkout](../). On a fresh clone, prepare the environment below before running these checks. Its `backend/schema.sql` and `data/university.sqlite` belong to the full project. Keep the practice lab’s schema and example data in their own folder.

```bash
# Start in the repository root.
git status --short --branch
source .venv/bin/activate
python -c "import sys; print(sys.executable)"
python -m unittest -v
python -m scripts.validate_students --dir data/synthetic
```

The application suite checks SQLite and CSV handling. The 15 practice tests run separately in Step 1. For database setup on a new machine, follow [Guide 02](02_Database_and_Data_Generation.md).

### Prepare a fresh environment

Open the repository root containing [requirements.txt](../requirements.txt). If the environment is missing, create it once.

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
uv pip check
```

Cache the BGE Small model once while online. Then run the [offline stack test](../verify_stack.py).

```bash
python -c 'from sentence_transformers import SentenceTransformer; SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")'
python verify_stack.py
```

The test writes temporary Chroma records, retrieves a passage with LangGraph and checks Streamlit rendering. It leaves the student database unchanged.

### Dependencies for later guides

The current dependency file covers the stack check and student data tools. Add PyMuPDF before the PDF exercise, pytest for the later example tests, and FastAPI, Uvicorn, httpx, python-multipart and python-dotenv when implementing the API. Record tested versions in the dependency file as you add features. Keep the existing Pydantic v2 dependency and [Git exclusions](../.gitignore).

## Step 4. Configure local services

If needed, run `ollama pull qwen2.5:3b-instruct` once before testing. The brief gives example model sizes and requires a local Ollama model. Begin with this installed model, measure its output, and compare a larger model only if useful.

```bash
ollama list
ollama run qwen2.5:3b-instruct "Respond with only the word ready."
curl -fsS http://127.0.0.1:11434/api/tags
```

If Ollama is unavailable, follow the [macOS setup guide](https://docs.ollama.com/macos), launch the app or run `ollama serve` in a separate terminal, then pull your chosen model if missing. Use the exact tag from `ollama list`.

The database helper already reads `DATA_DIR` from the environment. The following settings are a proposed `.env.example` for the future API and Compose services. Keep secrets out of this file.

```dotenv
DATA_DIR=./data
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b-instruct
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
CLOUD_FALLBACK_ENABLED=false
TOP_K=3
MOCK_LLM=false
API_URL=http://127.0.0.1:8000
```

After saving the example in the repository root, use `set -a`, then `source .env.example`, then `set +a` in that directory. Read settings with `os.environ` or a Pydantic settings class. Parse booleans explicitly because `bool("false")` evaluates to true. Keep cloud fallback disabled by default. If added, place it behind a configuration switch and disclose its use in the README.

**Pass condition.** The import check succeeds, the selected model replies, and you can point to the dependency file used for the build.

## Step 5. Establish a repeatable starting point

1. Use [Guide 02](02_Database_and_Data_Generation.md) to verify the four CSVs and inspect the database. A fresh checkout needs a single load.
2. Inspect `git status --short` and keep virtual environments, secrets, judge inputs and runtime databases out of commits. Preserve the synthetic CSVs, prompts, validation output and tests.
3. After the database checks, begin [official document collection](03_Document_Processing.md).

---

[Series map](13_System_Architecture.md) · [SQLite, synthetic student data and CSV imports →](02_Database_and_Data_Generation.md)
