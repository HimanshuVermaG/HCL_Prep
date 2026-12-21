# HCL_Prep
HCL Hackathon Preparation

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
