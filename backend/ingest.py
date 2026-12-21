"""Single-writer publication across persistent vectors, SQLite and the Annex B export."""
import csv
import hashlib
import json
import logging
import os
import tempfile
import threading
from contextlib import closing
from pathlib import Path

from backend.db import connect, initialize
from backend.documents import Source, chunk_pages, extract
from backend.retrieval import Index
from backend.rules import extract_rules

log = logging.getLogger(__name__)


class Conflict(ValueError):
    pass


def published(db):
    rows = db.execute("""SELECT metadata FROM sources JOIN uploads USING(doc_id)
                         WHERE status='ready' ORDER BY doc_id""")
    return {s.doc_id: s for s in (Source.model_validate_json(row[0]) for row in rows)}


def export_register(db, path):
    """Write an atomic CSV snapshot from the same source rows used by the API."""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".register-",
                                     delete=False, encoding="utf-8", newline="") as tmp:
        try:
            writer = csv.DictWriter(tmp, fieldnames=list(Source.model_fields), lineterminator="\n")
            writer.writeheader()
            writer.writerows(s.model_dump() for s in published(db).values())
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


class Store:
    def __init__(self, path, index=None):
        self.path = Path(path)
        self.register = self.path.parent / "source_register.csv"
        self.lock = threading.RLock()
        with closing(connect(path)) as db:
            initialize(db)
            self.index = index if index is not None else Index(self.path.parent / "chroma")
            with db:
                for row in db.execute("SELECT doc_id FROM uploads WHERE status='pending'").fetchall():
                    self.index.discard(row[0])
                    db.execute("UPDATE uploads SET status='failed',error='Interrupted' WHERE doc_id=?", (row[0],))
            if published(db):
                export_register(db, self.register)

    def ingest(self, source, data, media):
        digest = hashlib.sha256(data).hexdigest()
        doc = source.doc_id
        with self.lock, closing(connect(self.path)) as db:
            existing = db.execute("""SELECT sha256,metadata FROM sources LEFT JOIN uploads USING(doc_id)
                                     WHERE doc_id=?""", (doc,)).fetchone()
            if existing:
                if existing[0] != digest or json.loads(existing[1]) != source.model_dump():
                    raise Conflict("ID already used. Assign each new version a unique doc_id.")
                count = db.execute("SELECT count(*) FROM passages WHERE doc_id=?", (doc,)).fetchone()[0]
                return dict(doc_id=doc, status="already_indexed", chunks_indexed=count)
            with db:
                db.execute("""INSERT INTO uploads(doc_id,sha256,status,media_type) VALUES(?,?,'pending',?)
                              ON CONFLICT(doc_id) DO UPDATE SET sha256=excluded.sha256,status='pending',
                                  media_type=excluded.media_type,error=NULL""", (doc, digest, media))
            staged = False
            exported = False
            try:
                pages = extract(data, media)
                chunks = list(chunk_pages(source, pages, self.index.tokenizer))
                if not chunks:
                    raise ValueError("No indexable text")
                staged = True
                self.index.publish(source, chunks)
                with db:
                    db.execute("INSERT INTO sources VALUES (?,?)", (doc, source.model_dump_json()))
                    db.executemany("INSERT INTO pages VALUES (?,?,?,?,?)",
                                   [(doc, p.page, p.printed_label, p.text, int(p.ocr)) for p in pages])
                    db.executemany("INSERT INTO passages VALUES (?,?,?,?,?,?,?)", [
                        (c.chunk_id, doc, c.page, c.section, c.original, c.search, json.dumps(c.spans))
                        for c in chunks])
                    reviews = extract_rules(db, source, pages, chunks)
                    db.execute("UPDATE uploads SET status='ready',content=? WHERE doc_id=?", (data, doc))
                    export_register(db, self.register)
                    exported = True
            except Exception as exc:
                if staged:
                    try:
                        self.index.discard(doc)
                    except Exception:
                        log.exception("Vector cleanup will be retried at startup")
                        raise
                with db:
                    db.execute("UPDATE uploads SET status='failed',error=? WHERE doc_id=?",
                               (type(exc).__name__, doc))
                if exported:
                    export_register(db, self.register)
                raise
            return dict(doc_id=doc, status="ready", chunks_indexed=len(chunks),
                        pages_ocr=[p.page for p in pages if p.ocr], review_required=reviews)

    def search(self, question, day, programme=None, batch=None, limit=3):
        with self.lock, closing(connect(self.path)) as db:
            sources = {k: s for k, s in published(db).items() if s.applies(day, programme, batch)}
            hits = self.index.rank(question, sources, limit)
            results = []
            for cid, distance in hits:
                row = db.execute("SELECT * FROM passages WHERE chunk_id=?", (cid,)).fetchone()
                if not row or row["doc_id"] not in sources:
                    continue
                meta = sources[row["doc_id"]]
                results.append(dict(chunk_id=cid, doc_id=meta.doc_id, title=meta.title,
                                    version=meta.version, effective_from=meta.effective_from,
                                    section=row["section"], page=row["page"], spans=json.loads(row["spans"]),
                                    original_text=row["original_text"], distance=distance))
            return results
