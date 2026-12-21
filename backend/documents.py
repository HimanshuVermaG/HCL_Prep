"""Annex B validation, page extraction and source-preserving chunking."""
import hashlib
import os
import re
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

import pymupdf
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_BYTES = 20 * 1024 * 1024
AUTHORITY = {
    "statute": 1, "ordinance": 1, "regulation": 1, "academic regulation": 1,
    "circular": 2, "notification": 2, "notice": 3, "department notice": 3,
    "faq": 4, "handbook": 4, "unofficial": 5,
}
ID = r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}"


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_max_length=1024)
    doc_id: str = Field(pattern=f"^{ID}$")
    title: str = Field(min_length=1, max_length=200)
    issuer: str = Field(min_length=1)
    authority_level: int = Field(ge=1, le=5, strict=True)
    doc_type: str
    version: str = Field(min_length=1, max_length=48)
    effective_from: str
    effective_to: str
    supersedes: str
    scope_programmes: str
    scope_batches: str
    provenance: str = Field(min_length=1)
    retrieved_on: str
    synthetic: Literal["Y", "N"]

    @field_validator("authority_level", mode="before")
    @classmethod
    def level(cls, value):
        # Accept the same decimal digit used by a CSV register.
        return int(value) if isinstance(value, str) and value in list("12345") else value

    @model_validator(mode="after")
    def validate_source(self):
        if AUTHORITY.get(self.doc_type.lower()) != self.authority_level:
            raise ValueError("Document type and authority must match Annex A")
        if self.issuer.lower() in {"unknown", "n/a", "none"}:
            raise ValueError("Supply the issuing authority")
        for value in self.model_dump().values():
            if isinstance(value, str) and (re.search(r"[\x00-\x1f]", value) or value.startswith(("=", "+", "-", "@"))):
                raise ValueError("Invalid register field")
        for value in [self.retrieved_on, self.effective_from] + ([self.effective_to] if self.effective_to else []):
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError("Use YYYY-MM-DD")
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Validity period is reversed")
        for ref in self.references():
            if not re.fullmatch(ID + r"(?:#[\w.-]+)?", ref) or ref.split("#")[0] == self.doc_id:
                raise ValueError("Provide another document ID or document#section")
        for value in (self.scope_programmes, self.scope_batches):
            parts = split_scope(value)
            if not all(parts) or ("ALL" in parts and value != "ALL"):
                raise ValueError("Use ALL or a nonempty scope list")
        if self.scope_batches != "ALL" and not all(
            re.fullmatch(r"[0-9]{4}\+?", item) for item in split_scope(self.scope_batches)
        ):
            raise ValueError("Use ALL, admission years or a year followed by +")
        return self

    def references(self):
        return [s.strip() for s in self.supersedes.split(";")] if self.supersedes else []

    def applies(self, day, programme=None, batch=None):
        if not self.effective_from <= day <= (self.effective_to or "9999-12-31"):
            return False
        if self.scope_programmes != "ALL" and programme not in split_scope(self.scope_programmes):
            return False
        return self.scope_batches == "ALL" or (batch is not None and any(
            batch >= int(b[:-1]) if b.endswith("+") else batch == int(b)
            for b in split_scope(self.scope_batches)
        ))


def split_scope(value):
    return [s.strip() for s in re.split("[,;]", value)]


@dataclass(frozen=True)
class Page:
    page: int
    printed_label: str
    text: str
    ocr: bool = False


def tessdata():
    if os.environ.get("TESSDATA_PREFIX"):
        return os.environ["TESSDATA_PREFIX"]
    tool = shutil.which("tesseract")
    paths = [Path("/usr/share/tesseract-ocr/5/tessdata"), Path("/usr/share/tessdata")]
    if tool:
        paths.insert(0, Path(tool).resolve().parents[1] / "share/tessdata")
    return next((str(p) for p in paths if (p / "eng.traineddata").is_file()), None)


def pdf_pages(data, *, ocr=True):
    if not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF header")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass or not 1 <= len(pdf) <= 300:
                raise ValueError("Expected an unencrypted PDF with 1 to 300 pages")
            for i, page in enumerate(pdf, 1):
                text = page.get_text("text", sort=True)
                scanned = bool(page.get_images()) and len(text.strip()) < 32
                if scanned and ocr:
                    if page.rect.width * page.rect.height > 2_000_000:
                        raise ValueError(f"Page {i} too large for OCR")
                    tp = page.get_textpage_ocr(language="eng", dpi=220, full=True, tessdata=tessdata())
                    text = page.get_text("text", textpage=tp, sort=True)
                yield Page(i, page.get_label() or str(i), text, scanned and ocr)
    except (RuntimeError, pymupdf.FileDataError) as exc:
        raise ValueError("Could not read PDF or run OCR. Check the file and English tessdata.") from exc


def extract(data, media):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Expected a nonempty file of at most 20 MiB")
    if media == "application/pdf":
        pages = []
        total = 0
        for p in pdf_pages(data):
            total += len(p.text)
            if total > 2_000_000:
                raise ValueError("Document exceeds the extracted text limit")
            pages.append(p)
    else:
        if media != "text/plain" or data.startswith(b"%PDF-") or len(data) > 2_000_000:
            raise ValueError("Expected UTF-8 text or PDF")
        pages = [Page(1, "1", data.decode("utf-8-sig"))]
    if not any(re.search(r"\w", p.text) for p in pages):
        raise ValueError("No readable text. Inspect scans and OCR before uploading.")
    for p in pages:
        if re.search(r"[\x00-\x08\x0e-\x1f]", p.text):
            raise ValueError("Binary data is not supported")
        if re.search(r"(?i)\b(?:roll|enrol[l]?ment|registration|student)\s*(?:no\.?|number|id)\s*[:|]?\s*(?:\w*\d{3,}|(?:full\s+)?name\b)", p.text):
            raise ValueError("Possible student identifiers. Redact personal data before ingestion.")
    return pages


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    section: str
    original: str
    search: str
    spans: list[dict]

    @property
    def page(self):
        return self.spans[0]["page"]


LABEL = re.compile(r"^(?:(?:section|clause|article)\s+)?(\d+(?:\.\d+)*)[.):]?(?:\s+|$)", re.I)


def normalize(text):
    return " ".join(text.split())


def blocks(pages):
    """Keep numbered clauses, continuations and table context together."""
    section, spans, context, previous = "", [], "", ""
    for p in pages:
        if not p.text.strip():
            if spans:
                yield section, context, spans
            section, spans, context, previous = "", [], "", ""
            continue
        for line in re.finditer(r"[^\n]+", p.text):
            s = line.group().strip()
            if not s:
                continue
            new_page = bool(spans and spans[-1]["page"] != p.page)
            continued = (previous.endswith((",", "-", ":")) or
                         (not previous.endswith((".", "!", "?")) and s[0].islower()))
            table = "|" in s or bool(re.search(r"\S {3,}\S", s))
            label = LABEL.match(s) if "|" not in s else None
            title = not table and s.isupper() and len(s) < 110
            if label or title or (new_page and not continued):
                if spans:
                    yield section, context, spans
                section = label[1] if label else (s if title else "")
                context, spans = "", []
            if table and not label and not context:
                context = normalize(s)
            if not spans or new_page:
                spans.append({"page": p.page, "start": line.start(), "end": line.end()})
            else:
                spans[-1]["end"] = line.end()
            previous = s
    if spans:
        yield section, context, spans


def chunk_pages(meta, pages, tokenizer, limit=480, overlap=48):
    """Offsets are character positions in unmodified page text, end exclusive."""
    lookup = {p.page: p.text for p in pages}
    for section, header, spans in blocks(pages):
        text = "\n".join(lookup[s["page"]][s["start"]:s["end"]] for s in spans)
        prefix = normalize(f"{meta.title} {section} {header}")
        encode = lambda s: tokenizer(s, add_special_tokens=False, return_offsets_mapping=True,
                                     truncation=False, verbose=False)["offset_mapping"]
        capacity = limit - len(encode(prefix)) - 2
        if capacity <= overlap:
            raise ValueError("Title or table header exceeds token budget")
        offsets = encode(text)
        pos = 0
        while pos < len(offsets):
            end = min(pos + capacity, len(offsets))
            start_char = offsets[pos][0] if pos else 0
            while True:
                end_char = offsets[end-1][1] if end < len(offsets) else len(text)
                original = text[start_char:end_char]
                search = normalize(prefix + " " + original)
                if len(encode(search)) + 2 <= limit:
                    break
                end -= 1
                if end <= pos:
                    raise ValueError("Unable to split text within token budget")
            refs, cursor = [], 0
            for source in spans:
                n = source["end"] - source["start"]
                left, right = max(0, start_char-cursor), min(n, end_char-cursor)
                if left < right:
                    refs.append(dict(page=source["page"], start=source["start"]+left,
                                     end=source["start"]+right))
                cursor += n+1
            key = f"{meta.doc_id}:{meta.version}:{refs[0]['page']}:{refs[0]['start']}"
            yield Chunk(hashlib.sha256(key.encode()).hexdigest(), section, original, search, refs)
            if end == len(offsets):
                break
            pos = max(pos+1, end-overlap)
