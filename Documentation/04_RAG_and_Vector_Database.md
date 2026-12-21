# 04 · RAG, embeddings and persistent ChromaDB

[← Document processing and live ingestion](03_Document_Processing.md) · [Series map](13_System_Architecture.md) · [Ollama, local inference and prompt design →](05_Ollama_and_LLM.md)

**Outcome.** Find the right published passage for a question and return enough evidence to verify a citation.

**Before you start.** Use a searchable public PDF and a known page from [Guide 03](03_Document_Processing.md). The full environment needs PyMuPDF, sentence-transformers and chromadb.

The existing [stack check](../verify_stack.py) exercises BGE, ChromaDB and LangGraph using temporary fictional passages. Real policy retrieval requires the [source register](03_Document_Processing.md). Keep student attendance, exam results and names in SQLite and outside the document index.

## Step 1. Understand the retrieval path

A student asks “Can I sit my exams if I missed classes?” The source might call this “minimum attendance for admission to the examination.” An embedding model converts both strings to vectors so semantically related passages can be retrieved even when the words differ. Chroma stores vectors, IDs and associated information. Retrieval-augmented generation (RAG) passes selected evidence to the answer model.

| Operation | Input | Result |
|---|---|---|
| Index | Passage text, source ID and page | Persistent vector and stable ID |
| Retrieve | Student's policy question | Ranked candidate passages |
| Resolve | Candidate subjects, date, programme and batch | Applicable rule and related clauses |
| Ground | Verified evidence and tool results | Answer with resolvable citations |

The lab's embedding helper (`student-assistant-lab/models.py`) uses `BAAI/bge-small-en-v1.5` with normalised vectors on CPU and local cached weights. The following warm-up runs from the full project environment, where the model can be downloaded on first use.

```python
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("BAAI/bge-small-en-v1.5")
texts = ["What attendance is necessary?", "Minimum class attendance", "Hostel fees"]
vectors = model.encode(texts, normalize_embeddings=True)
print(vectors.shape)
print("Attendance", float(vectors[0] @ vectors[1]))
print("Fees", float(vectors[0] @ vectors[2]))
```

Expect three vectors of 384 components and check which passage scores higher. This tiny example checks installation and intuition. Evaluate retrieval with actual university clauses in [Guide 11](11_Evaluation_and_Testing.md).

## Step 2. Search one page end to end

Choose one searchable PDF from [Guide 03](03_Document_Processing.md). Save this standalone experiment as `scripts/retrieve_page.py`. It indexes one page in a separate practice collection. The first run may download embedding model weights. Replace the filename, ID and page in the example command.

```python
import sys
from pathlib import Path
import chromadb
import pymupdf
from sentence_transformers import SentenceTransformer

filename, doc_id, page_arg, question = sys.argv[1:]
page = int(page_arg)
with pymupdf.open(filename) as pdf:
    if not 1 <= page <= len(pdf):
        raise ValueError("Page outside PDF")
    words = pdf[page - 1].get_text("text", sort=True).split()

if not words:
    raise ValueError("No extractable text. Inspect the scan or run OCR.")

# A small overlapping window makes retrieval easy to inspect in this exercise.
chunks = [" ".join(words[i:i + 100]) for i in range(0, len(words), 80)]
encoder = SentenceTransformer("BAAI/bge-small-en-v1.5")
client = chromadb.PersistentClient(path=str(Path("data") / "practice-chroma"))
collection = client.get_or_create_collection("page_exercise", embedding_function=None)
ids = [f"{doc_id}-p{page}-{i}" for i in range(len(chunks))]
collection.upsert(
    ids=ids,
    documents=chunks,
    embeddings=encoder.encode(chunks, normalize_embeddings=True).tolist(),
    metadatas=[{"doc_id": doc_id, "page": page} for _ in chunks],
)
hits = collection.query(
    query_embeddings=encoder.encode([question], normalize_embeddings=True).tolist(),
    n_results=min(3, collection.count()),
    include=["documents", "metadatas", "distances"],
)
for meta, text in zip(hits["metadatas"][0], hits["documents"][0]):
    print(meta, text, end="\n\n")
```

```bash
python -m scripts.retrieve_page documents/regulations.pdf REG-2024 14 \
  "What is the minimum attendance required for examinations?"
```

Check the returned text word by word against the PDF. The collection persists across runs. Try an unrelated question and observe that the database may still return passages. A nearest neighbour is a candidate, never proof that the question is answerable.

## Step 3. Separate ingestion from query execution

1. **Extract once on ingestion.** Inspect reading order, repeated headers, page labels, tables and footnotes. Save original PDF page numbers starting at 1 and printed page labels separately where they differ. Store a source reference to the original file.
2. **Split by meaning.** Prefer complete clauses. Preserve headings, exceptions, nearby definitions and table headers. Split long clauses within the embedding model's input limit. Measure truncation and inspect an example before increasing chunk size.
3. **Assign stable identities.** Keep `chunk_id`, `doc_id`, version, page, section and source text. Put structured fields and the untouched quotation in SQLite. A suggested key is `doc_id:version:page:chunk_number`.
4. **Embed in batches.** Start with `BAAI/bge-small-en-v1.5`. The brief also permits `all-MiniLM-L6-v2`. Record the embedding model and parameters. When changing models, create a separate collection and re-embed all passages.
5. **Search only active sources.** Resolve programme, batch and date where known. Restrict candidates using eligible document IDs or validated metadata. Retrieve top-k relevant passages, then gather referenced clauses and amendments from SQLite. Apply [Guide 07](07_Rule_Engine.md) before composing the answer.
6. **Verify each claim.** A student should be able to open the cited page and check the answer. Require an evidence ID and supporting quotation for each factual claim. Build titles, dates and page numbers from stored metadata. Never accept fabricated model citations.

Use [Sentence Transformers](https://sbert.net/docs/quickstart.html) for encoding, a [persistent Chroma client](https://docs.trychroma.com/docs/run-chroma/clients) for storage and [Chroma queries](https://docs.trychroma.com/docs/querying-collections/query-and-get) for retrieval. Load the encoder once per service process. Keep the serving index in a different directory from the exercise.

## Step 4. Apply the correct scope and preserve citations

Create `backend/retrieval.py` with two independent operations. The indexing operation writes a new version only after document validation. Querying should only encode the question. Obtain eligible ready document IDs from SQLite and pass them to the query function. Return no candidates when the permitted set is empty.

```python
def ranked_passages(collection, encoder, question, eligible_docs, k=3):
    ids = sorted(set(eligible_docs))
    if not ids or k <= 0 or collection.count() == 0:
        return []
    vector = encoder.encode([question], normalize_embeddings=True).tolist()
    result = collection.query(
        query_embeddings=vector,
        where={"doc_id": {"$in": ids}},
        n_results=min(k, collection.count()),
        include=["metadatas", "distances", "documents"],
    )
    return [
        {"id": cid, "metadata": meta, "text": text, "distance": distance}
        for cid, meta, text, distance in zip(
            result["ids"][0], result["metadatas"][0],
            result["documents"][0], result["distances"][0], strict=True)
    ]
```

A vector search can return weak candidates even for an unrelated question. Inspect the distance distribution for correct and incorrect matches on your evaluation set before selecting any cutoff. The distance depends on the collection metric. Keep numeric distances separate from calibrated probabilities.

For each candidate, fetch its original passage by ID, resolve the document version and look up any linked exceptions. A binding decision requires a separate check for superseding rules in SQLite. For a factual claim, return the source ID, title, applicable clause or page, version and effective date. For a procedure, require evidence for each individual step.

## Step 5. Diagnose bad retrieval

| Observation | What to inspect | Change to test |
|---|---|---|
| Correct section absent from index | PDF extraction and OCR | Re-extract only affected pages |
| Correct section indexed but missing from top k | Query phrasing, headings and chunk size | Keep heading with paragraph and compare k = 3 and 5 |
| Old regulation ranks first | Metadata and rule resolver | Filter scope and retrieve amendments separately |
| Correct text, wrong page | PDF index versus printed numbering | Keep both labels and use the verified page in citations |
| Irrelevant answer for unrelated topic | Evidence gate | Require direct support or abstain |
| Index disappears after restart | Chroma path and container volume | Reopen the same persistent collection and inspect its count |

Run three questions with known pages and one unsupported question. Save retrieved IDs and rank for each. Repeat after restart and check the encoder name, vector dimension, collection and count before comparing results.

**Pass condition.** A known answer returns the expected page after a restart without re-indexing. An unrelated question can retrieve candidates but must produce `not_found` after evidence validation.

---

[← Document processing and live ingestion](03_Document_Processing.md) · [Series map](13_System_Architecture.md) · [Ollama, local inference and prompt design →](05_Ollama_and_LLM.md)
