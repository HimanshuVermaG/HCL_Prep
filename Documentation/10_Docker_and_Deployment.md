# 10 · Git, Docker Compose and deployment

[← Streamlit and the student experience](09_Streamlit_Frontend.md) · [Series map](13_System_Architecture.md) · [Evaluation, testing and performance measurement →](11_Evaluation_and_Testing.md)

**Outcome.** Run the API and UI together with persistent storage, then reproduce the build from a clean checkout.

**Before you start.** Complete the application entry points in [Guide 08](08_FastAPI_Backend.md) and [Guide 09](09_Streamlit_Frontend.md). Use Docker Desktop, Git and a running host Ollama instance.

## Step 1. Separate source files from runtime data

A reproducible deployment has three layers. Git contains source files, verifiable inputs and setup instructions. Docker builds the Python environment. Runtime volumes preserve data that should survive service restarts.

| Include in Git | Keep local or regenerate |
|---|---|
| Code, Dockerfile, Compose and dependency files | Local virtual environments and image layers |
| Example configuration with safe values | Personal configuration, tokens and credentials |
| Source register, approved documents or download URLs | Unreviewed uploads or temporary files |
| Synthetic CSVs, prompts and validation reports | Real personal records, which must never be used |
| Reviewed audit examples and evaluation reports | Raw logs and working indexes |

From the full repository, review the current state before committing.

```bash
git status --short
git diff --stat
git log -5 --oneline
docker version
docker compose version
ollama list
```

A fresh Git repository has no log until the first commit. Commit a working increment when each component is ready. Use `git add` with named paths and inspect `git diff --cached` before committing. Keep each member's own work attributable.

## Step 2. Build an image from the resolved dependencies

The repository currently contains the database tools and stack check. The Dockerfile and Compose example below depend on future API and UI entry points and their dependencies. The sample assumes the proposed layout and uses one image for both services. Create a `.dockerignore` excluding `.venv`, `.git`, `.env`, caches and generated databases. Mount runtime data separately.

**Dockerfile**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
COPY scripts scripts
COPY prompts prompts
```

Create `.dockerignore`. Keep runtime data out of the image. Compose will mount the necessary directories.

```text
.git
.env
.venv
__pycache__
**/__pycache__
*.log
data
documents
reports
```

If OCR is enabled, add its system packages and language data to the image and verify at least one scanned page. The basic image above assumes text extraction. If your tests run inside the image, copy the test directory in a separate testing stage.

## Step 3. Define the services and volumes

**compose.yaml**

```yaml
services:
  api:
    build: .
    command: ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
    ports: ["127.0.0.1:8000:8000"]
    environment:
      DATA_DIR: /app/data
      HF_HOME: /models
      OLLAMA_BASE_URL: http://host.docker.internal:11434
      OLLAMA_MODEL: qwen2.5:3b-instruct
      EMBEDDING_MODEL: BAAI/bge-small-en-v1.5
      CLOUD_FALLBACK_ENABLED: "false"
      TOP_K: "3"
      MOCK_LLM: "false"
    volumes:
      - ./data:/app/data
      - ./documents:/app/documents:ro
      - model_cache:/models
  ui:
    build: .
    command: ["python", "-m", "streamlit", "run", "frontend/app.py", "--server.address=0.0.0.0"]
    ports: ["127.0.0.1:8501:8501"]
    environment:
      API_URL: http://api:8000
      DEMO_STUDENT_ID: "S1001"
    depends_on:
      - api
volumes:
  model_cache:
```

S1001 is a valid synthetic ID in the application database. Remove the demo ID for anonymous access. The [database helper](../backend/db.py) resolves `DATA_DIR=/app/data` to `/app/data/university.sqlite`. The bind mount also supplies the four synthetic CSVs and `synthetic_scenarios.json`. Store Chroma under the same runtime directory. Use one API worker for this embedded design. Initialise missing tables at startup, load validated synthetic fixtures into an empty database and index only missing source versions. Include OCR dependencies in the image if needed. Verify that the container reaches Ollama through [Docker Desktop host networking](https://docs.docker.com/desktop/features/networking/networking-how-tos/). Service startup order alone does not guarantee readiness.

| Caller | Correct destination in this setup |
|---|---|
| Browser on the Mac | `http://127.0.0.1:8501` |
| Mac terminal testing FastAPI | `http://127.0.0.1:8000` |
| UI container calling the API | `http://api:8000` |
| API container calling host Ollama | `http://host.docker.internal:11434` |

A container's localhost refers to that container. If the API cannot reach the host model, test connectivity from the API container before changing application code. Keep host exposure limited to what the local demo needs.

## Step 4. Start services and prove readiness

**After implementation**, stop development servers and test the packaged app.

```bash
docker compose config --quiet
docker compose up --build
```

In a second terminal, check `curl -fsS http://127.0.0.1:8000/health`. The [loader](../scripts/load_students.py) already works from Python. After building the API container, verify the mounted data path and run the validator.

```bash
docker compose exec api python -c "from backend.db import DB; print(DB)"
docker compose exec api python -m scripts.validate_students --dir /app/data/synthetic
```

If startup has not seeded a fresh database, load the cohort once with `docker compose exec api python -m scripts.load_students --dir /app/data/synthetic --synthetic`. Repeated imports reject duplicate keys. Place judge CSVs in `data/test_students/` and append them without the synthetic cohort checks.

```bash
docker compose exec api python -m scripts.load_students --dir /app/data/test_students
```

Use a second shell to inspect status and recent logs.

```bash
docker compose ps
docker compose logs --tail 60 api
docker compose logs --tail 30 ui
docker compose exec api python -c "import os,httpx; print(httpx.get(os.environ['OLLAMA_BASE_URL'] + '/api/tags', timeout=5).status_code)"
curl -fsS http://127.0.0.1:8000/health
```

Check every component status. Download embedding weights in the container's model cache on first use or prepare them during setup. Host model caches and container caches are separate. Run one real question to warm the application before measuring latency. Record any warm-up policy.

## Step 5. Rehearse startup, restart and recovery

1. Record the source count, a test student's outcome and its trace ID.
2. Add a new document through the API and check a changed answer. Confirm the imported test student is present.
3. Restart with `docker compose restart`. Wait for readiness and repeat the queries. Inspect the old trace and verify the source count did not double.
4. Start from a clean checkout in another directory after stopping the first deployment. Confirm the documented startup can initialise a fresh database and retrieve official sources.
5. Stop the rehearsal with `docker compose down`. Preserve data volumes for later reuse. Avoid deleting a data volume during debugging.

**Recovery drill.** If the API starts with an empty database, compare the application's resolved SQLite path with the mount target. If Chroma returns no candidates, check the collection name, encoder ID and persistent directory. If the model is unavailable, confirm the configured model tag against the host's `ollama list`. Never silently enable a cloud provider to fix a local setup problem.

## Step 6. Release the verified commit

Complete the evaluation and disclosure checklist in [Guide 13](13_System_Architecture.md). Verify the exact commit with `git status` and `git log -1`. Create the required `final` tag only after the intended work is committed. Check for an existing tag first with `git tag --list final`. Never overwrite a submitted tag as part of routine development.

**Pass condition.** Start from a fresh checkout, upload an amendment, load a test student, ask a question, restart the containers and ask again. Both the new document and the student must remain available. Rehearse the standard `docker compose up` command.

---

[← Streamlit and the student experience](09_Streamlit_Frontend.md) · [Series map](13_System_Architecture.md) · [Evaluation, testing and performance measurement →](11_Evaluation_and_Testing.md)
