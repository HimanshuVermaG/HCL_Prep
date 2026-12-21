"""Conservative attendance clause extraction and scoped application of Annex A."""
import re
from decimal import Decimal


PARAMETER = "min_attendance_pct"
# Relief from the threshold (condonation, relaxation, waiver) is an exception, not a competing threshold.
EXCEPTION = "attendance_condonation"
RELIEF = re.compile(r"\b(?:condon\w*|relax\w*|waiv\w*|exempt\w*)\b", re.I)
# Only complete affirmative clauses in a controlled grammar can publish a threshold.
CLAUSE = re.compile(
    r"(?:(?:section|clause)\s+)?(?:\d+(?:\.\d+)*[.):]?\s+)?"
    r"(?:the\s+)?(?:minimum|required)\s+attendance(?:\s+requirement)?"
    r"(?:\s+for\s+(?:exam entry|examination entry|exams?|exam eligibility))?"
    r"\s*(?:is|shall be|must be|:|=)\s*(?:(at least|more than|above|>=|>)\s*)?"
    r"(\d{1,3}(?:\.\d+)?)\s*(?:%|percent)\.?", re.I)
UNCERTAIN = re.compile(r"\b(?:except|unless|condonation|waiver|however|subject to|exempt|ignore|instead)\b", re.I)


def extract_rules(db, source, pages, chunks):
    if source.authority_level == 5:
        return
    candidates, relief = [], []
    for c in chunks:
        text = c.original
        if not re.search(r"\battendance\b", text, re.I):
            continue
        if not re.search(r"%|percent|minimum|required|revised|waiv|threshold|amend", text, re.I):
            continue
        matches = [(line.strip(), CLAUSE.fullmatch(line.strip())) for line in text.splitlines()]
        hits = [(quote, m) for quote, m in matches if m]
        if not hits and RELIEF.search(text):
            relief.append(c)
            continue
        reason = None
        if any(pages[span["page"] - 1].ocr for span in c.spans):
            reason = "Verify OCR against the original page"
        elif len(hits) != 1 or len(re.findall(r"%|\bpercent\b", text, re.I)) != 1 or UNCERTAIN.search(text):
            reason = "Ambiguous attendance clause or exception"
        elif Decimal(hits[0][1][2]) > 100:
            reason = "Percentage outside 0–100"
        candidates.append((c, hits, reason))
    if not candidates and source.references():
        # A replacement with an unsupported grammar must not silently keep an old rule.
        for ref in source.references():
            if db.execute("""SELECT 1 FROM rule_registry WHERE parameter=? AND
                        (source_doc_id=? OR rule_id=?)""", (PARAMETER, ref, ref)).fetchone():
                candidates.append((chunks[0], [], "Replacement needs manual review"))
                break
    reviews = []
    for c, hits, reason in candidates:
        rule_id, quote = None, c.original
        if len(candidates) > 1:
            reason = reason or "Multiple attendance candidates require review"
        if reason:
            reviews.append({"page": c.page, "section": c.section, "reason": reason})
        else:
            quote, match = hits[0]
            section = c.section or f"page-{c.page}"
            rule_id = f"{source.doc_id}#{section}"
            operator = ">" if (match[1] or "").lower() in (">", "more than", "above") else ">="
            db.execute("""INSERT INTO rule_registry VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                       (rule_id, "Minimum attendance for exam entry", PARAMETER, operator,
                        match[2], source.scope_programmes, source.scope_batches, source.effective_from,
                        source.effective_to, source.doc_id, section))
        db.execute("INSERT INTO rule_evidence VALUES (?,?,?,?,?)",
                   (c.chunk_id, rule_id, PARAMETER, quote, reason))
    for c in relief:
        reason = "Attendance exception. Cite it with the decision, never apply it automatically"
        reviews.append({"page": c.page, "section": c.section, "reason": reason})
        db.execute("INSERT INTO rule_evidence VALUES (?,?,?,?,?)",
                   (c.chunk_id, None, EXCEPTION, c.original, reason))
    return reviews


def resolve(db, sources):
    """Consider all applicable sources independently of vector ranking."""
    rows = db.execute("""SELECT p.doc_id,p.page,p.section,e.quote,e.review_reason,r.rule_id,
                            r.operator,r.value,e.chunk_id
                         FROM rule_evidence e JOIN passages p USING(chunk_id)
                         LEFT JOIN rule_registry r ON e.rule_id=r.rule_id
                         WHERE e.parameter=? ORDER BY p.doc_id,p.page""", (PARAMETER,))
    choices = [dict(r) for r in rows if r["doc_id"] in sources]
    removed = {ref for r in choices if sources[r["doc_id"]].authority_level <= 2
               for ref in sources[r["doc_id"]].references()}
    active = [r for r in choices if r["doc_id"] not in removed and
              f"{r['doc_id']}#{r['section']}" not in removed and r["rule_id"] not in removed]
    if not active:
        return None, choices, "Circular supersession." if choices else "No applicable attendance clause."
    best = min(sources[r["doc_id"]].authority_level for r in active)
    active = [r for r in active if sources[r["doc_id"]].authority_level == best]
    latest = max(sources[r["doc_id"]].effective_from for r in active)
    top = [r for r in active if sources[r["doc_id"]].effective_from == latest]
    if any(r["review_reason"] for r in top):
        return None, top, "The applicable attendance clause needs manual review."
    if len({(r["operator"], Decimal(r["value"])) for r in top}) > 1:
        return None, top, "Equally ranked attendance rules conflict."
    reason = f"Authority level {best}, effective {latest}."
    if removed:
        reason += " Explicit supersession excluded " + ", ".join(sorted(removed)) + "."
    return top[0], choices, reason


def exceptions(db, sources):
    """Applicable condonation or relaxation clauses that an attendance answer must mention."""
    removed = {ref for s in sources.values() if s.authority_level <= 2 for ref in s.references()}
    rows = db.execute("""SELECT p.doc_id,p.page,p.section,e.quote FROM rule_evidence e
                         JOIN passages p USING(chunk_id) WHERE e.parameter=?
                         ORDER BY p.doc_id,p.page""", (EXCEPTION,))
    return [dict(r) for r in rows if r["doc_id"] in sources and r["doc_id"] not in removed
            and f"{r['doc_id']}#{r['section']}" not in removed]
