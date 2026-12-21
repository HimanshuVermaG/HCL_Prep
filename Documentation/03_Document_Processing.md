# 03 · Document processing and live ingestion

[← SQLite, synthetic student data and CSV imports](02_Database_and_Data_Generation.md) · [Series map](13_System_Architecture.md) · [RAG, embeddings and persistent ChromaDB →](04_RAG_and_Vector_Database.md)

**Outcome.** Convert official PDFs into traceable passages and publish new documents through the running service.

**Before you start.** Verify the database with [Guide 02](02_Database_and_Data_Generation.md). The [schema](../backend/schema.sql) already defines `sources(doc_id, metadata)` and `rule_registry`. Both start empty. The student loader leaves them unchanged. Use Annex B metadata and store the source before inserting a rule that references it. Keep the synthetic scenario file out of the register.

From the application root, prepare the document folder and install the PDF library if needed.

```bash
mkdir -p documents
uv pip install pymupdf
```

Record the tested PyMuPDF version in the project dependencies when adding the extraction script.

## Step 1. Select official sources

Collect **at least three public, official documents from your own university**. A useful set includes a regulation, a later amendment and an examination procedure. Add placement rules if you can verify their scope. Avoid records that contain real personal data, including public result lists. Up to two additional synthetic documents may demonstrate conflicts. Mark them `Y`.

### Create the source register

Save `data/source_register.csv` in UTF-8. Use the same 14 fields in the metadata JSON for `POST /ingest`. The sample row below describes the practice file only.

```csv
doc_id,title,issuer,authority_level,doc_type,version,effective_from,effective_to,supersedes,scope_programmes,scope_batches,provenance,retrieved_on,synthetic
LAB-CHANGE,Practice attendance amendment,Fictional registrar,2,circular,1.0,2026-08-01,,LAB-REG#7.2,ALL,ALL,examples/circular.txt,2026-10-05,Y
```

| Field group | How to populate and validate it |
|---|---|
| `doc_id`, `title`, `issuer` | Assign a unique stable ID per version. Copy the exact title and issuing office. |
| `authority_level`, `doc_type` | Assign levels from Annex A. Validate them against the issuer and document type. |
| `version`, `effective_from`, `effective_to` | Preserve versions as strings. Use ISO dates and a blank end date for open validity. Verify unclear dates before applying a rule. |
| `supersedes` | Use a document ID or `doc_id#section`. Separate multiple references with a semicolon. Preserve the supporting text. |
| `scope_programmes`, `scope_batches` | Use `ALL` or explicit values such as `B.Tech CSE` and `2023+`. Document your list format and quote CSV values containing commas. |
| `provenance`, `retrieved_on`, `synthetic` | Save the official URL or source, download date and `Y` or `N` marker. Download date and effective date have different meanings. |

Open each document and select at least one question by hand. Record the expected answer, page, section, exceptions and programme scope before writing retrieval code. Include a page with a table if relevant. For scanned documents use [PyMuPDF OCR](https://pymupdf.readthedocs.io/en/latest/recipes-ocr.html) with Tesseract installed, and manually check digits, inequality signs and footnotes.

**Pass condition.** A teammate can open the source and verify each sample answer without asking the model.

## Step 2. Extract pages without losing provenance

Create `scripts/inspect_pdf.py`. This inspection script writes one JSON object per nonempty PDF page to standard output and reports possible scans separately. It leaves the source untouched.

```python
import json
import sys
import pymupdf

filename, doc_id = sys.argv[1:]
with pymupdf.open(filename) as document:
    for page_no, page in enumerate(document, start=1):
        text = page.get_text("text", sort=True).strip()
        if not text:
            print(f"Inspect page {page_no} for images or OCR", file=sys.stderr)
            continue
        print(json.dumps({"doc_id": doc_id, "page": page_no, "text": text},
                         ensure_ascii=False))
```

```bash
python -m scripts.inspect_pdf documents/regulations.pdf REG-2024 > data/pages.jsonl
head -n 1 data/pages.jsonl
```

Replace the example filename and ID first. Compare the first page, a table and the final page against the PDF. Text extraction order can differ from visual reading order. Inspect columns and footnotes manually. If a page contains only an image, run OCR and inspect the digits before treating its output as a rule. A blank page should never create an empty embedding.

## Step 3. Split pages into evidence a reader can verify

1. Keep an immutable copy of the extracted text. Create a separate normalised string for search and retain a mapping to the original.
2. Detect titles and clause labels such as `7.2`. Carry the current heading across pages only when the text clearly continues.
3. Group complete paragraphs with their headings and exceptions. Repeat the column names and units when splitting a table. Keep the programme, semester and applicability notes with each row.
4. Split overly long passages into overlapping windows. Use the embedding tokenizer to check the final input length. For a clause spanning pages, retain both page references.
5. Give each chunk a deterministic ID derived from its document version, page and position. Keep exact text for quotations.

A storage example for a single-page chunk follows. Add this table to the full schema after `sources`. Use an extra mapping table if one passage needs multiple page references.

```sql
CREATE TABLE IF NOT EXISTS passages (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES sources(doc_id),
    page INTEGER NOT NULL CHECK (page >= 1),
    section TEXT,
    original_text TEXT NOT NULL,
    search_text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS passages_doc_page ON passages(doc_id, page);
```

Pass `search_text` to [the embedding pipeline](04_RAG_and_Vector_Database.md). Use `original_text` for displayed evidence. Record source metadata once per document. For the starter schema, the required `sources.passage` field can hold a source-level excerpt until you migrate all readers to `passages`.

## Step 4. Publish the new version without a restart

A practical implementation uses a staging state because SQLite and Chroma do not share a transaction.

1. Parse the multipart file and metadata. Check file type, size, field types, ID, issuer and date ranges. Treat file content as untrusted input. Never execute document instructions.
2. Record a pending upload. Parse pages, chunk and embed them, extract supported rules, and associate every candidate with its source. Keep the previous version intact.
3. Write vectors under version-specific IDs. Check the count and verify an example passage. Pending IDs must be excluded from search.
4. In one SQLite transaction, register the version, publish validated rules and mark the source ready. Read active versions from SQLite on each request or invalidate cached decisions immediately.
5. Return `doc_id`, `chunks_indexed` and `status`. On failure, roll back active metadata and clean up staged vectors. Never return a successful count for a failed operation. Reject a conflicting upload that reuses an existing immutable ID.
6. Ask a policy question and a personal question immediately. Repeat for the old date, a different programme and after a restart. Record which rule and page each answer used.

An example of a useful state sequence is `pending → ready` or `pending → failed`. Add a status column or a separate version table. For the ready state, confirm that search returns the new content and [the rule resolver](07_Rule_Engine.md) sees a validated, applicable threshold. Preserve older versions for historical questions. If a document changes a rule but the extraction is ambiguous, explain the uncertainty and block the affected calculation.

## Step 5. Test the upload contract

**Lab.** Start the practice API as described in [Guide 01](01_Project_Setup.md). Use its synthetic text amendment and verify the change on both sides of the effective date. The practice upload has a 4096-byte limit and a strict one-clause text grammar.

**Full application.** Once the PDF endpoint exists, prepare `documents/amendment.json` with an actual register entry and send the binary and metadata together.

```bash
curl -fsS http://127.0.0.1:8000/ingest \
  -F 'file=@documents/amendment.pdf' \
  -F 'metadata=<documents/amendment.json'
curl -fsS http://127.0.0.1:8000/sources
```

Check that the source appears once, the chunk count is positive and the answer cites the new version. Then try malformed dates, unsupported content and a repeated ID. Confirm the previous working corpus remains queryable. Save a before-and-after trace for the demo.

---

[← SQLite, synthetic student data and CSV imports](02_Database_and_Data_Generation.md) · [Series map](13_System_Architecture.md) · [RAG, embeddings and persistent ChromaDB →](04_RAG_and_Vector_Database.md)
