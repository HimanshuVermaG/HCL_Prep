"""Seed documents in effective-date order. Repeating the command is safe.

Default: the submission set in documents/ (official sources plus at most two synthetic mocks).
--dev: only the fictional Aldermere corpus in documents/dev. Use a separate DATA_DIR for it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.db import DB, ROOT
from backend.documents import Source
from backend.ingest import Store


def main():
    folder = ROOT / ("documents/dev" if "--dev" in sys.argv[1:] else "documents")
    sources = [(Source.model_validate_json(p.read_text()), p) for p in folder.glob("*.json")]
    store = Store(DB)
    for source, path in sorted(sources, key=lambda item: (item[0].effective_from, item[0].doc_id)):
        media = "application/pdf" if path.with_suffix(".pdf").is_file() else "text/plain"
        data = path.with_suffix(".pdf" if media == "application/pdf" else ".txt").read_bytes()
        print(store.ingest(source, data, media))


if __name__ == "__main__":
    main()
