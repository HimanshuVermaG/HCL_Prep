"""Print one JSON record per readable page. Diagnostics go to stderr."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.documents import MAX_BYTES, pdf_pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("doc_id")
    parser.add_argument("--ocr", action="store_true", help="Use local English OCR on scans")
    args = parser.parse_args()
    if args.file.stat().st_size > MAX_BYTES:
        parser.error("File exceeds 20 MiB")
    for page in pdf_pages(args.file.read_bytes(), ocr=args.ocr):
        if page.ocr:
            print(f"Review OCR on page {page.page} before applying rules", file=sys.stderr)
        if not page.text.strip():
            print(f"Inspect page {page.page} for images or OCR", file=sys.stderr)
            continue
        print(json.dumps(dict(doc_id=args.doc_id, page=page.page, text=page.text,
                              printed_label=page.printed_label, ocr=page.ocr), ensure_ascii=False))


if __name__ == "__main__":
    main()
