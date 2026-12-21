"""Render the two synthetic mock documents allowed by the brief for conflict demonstrations.

Both are written by the hackathon team. Every page, title and issuer field states that they are
synthetic and not issued by Delhi Technological University. They reference DTU's real PG ordinance
by an assigned doc_id, which must match the ID used when that ordinance is ingested.
"""
import json
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.create_demo_documents import INK, OUT, put

RED = (0.62, 0.11, 0.11)
PALE = (0.99, 0.93, 0.93)
ISSUER = "Hackathon team - synthetic mock, not issued by DTU"
ORDINANCE = "DTU-ORD-PG"  # Assign this doc_id to the real PG ordinance at ingestion.


def mock_page(doc, title, code, day):
    page = doc.new_page(width=612, height=792)
    page.draw_rect((0, 0, 612, 8), fill=RED, color=None)
    put(page, 51, "SYNTHETIC MOCK    /    NOT ISSUED BY DELHI TECHNOLOGICAL UNIVERSITY",
        size=11, bold=True, color=RED)
    put(page, 110, title, size=24, bold=True)
    put(page, 142, f"{code}     /     Effective {day}     /     Version 1.0", size=11)
    page.draw_line((48, 165), (564, 165), color=RED)
    page.draw_rect((48, 690, 564, 748), fill=PALE, color=None)
    put(page, 714, "Created by the hackathon team to test conflict handling.", x=66, size=10,
        bold=True, color=RED)
    put(page, 732, "This is not an official Delhi Technological University document.", x=66,
        size=10, bold=True, color=RED)
    return page


def save(doc, name, meta):
    pdf = OUT / f"{name}.pdf"
    doc.set_metadata({"title": meta["title"], "author": ISSUER})
    doc.save(pdf, deflate=True, garbage=4, no_new_id=True)
    doc.close()
    meta |= dict(issuer=ISSUER, version="1.0", effective_to="", provenance=f"documents/{name}.pdf",
                 retrieved_on="2026-12-21", synthetic="Y")
    pdf.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")


def attendance_circular():
    doc = pymupdf.open()
    code, title = "DTU-MOCK-ATT-2026", "Mock circular: M.Tech CSE attendance"
    page = mock_page(doc, title, code, "1 August 2026")
    put(page, 215, "Purpose", size=17, bold=True)
    for i, line in enumerate((
            "This synthetic circular tests explicit supersession. It replaces the",
            f"exam entry clause of {ORDINANCE} for M.Tech CSE students admitted",
            "in 2025 or later. All other clauses remain unchanged.")):
        put(page, 247 + i * 22, line)
    put(page, 368, "1.1   Attendance for examination entry", size=17, bold=True)
    put(page, 402, "Minimum attendance for exam entry is 80%.")
    put(page, 434, "Count attended classes separately for each course.")
    save(doc, "mock-mtech-attendance-circular", dict(
        doc_id=code, title=title + " (synthetic)", authority_level=2, doc_type="circular",
        effective_from="2026-08-01", supersedes=f"{ORDINANCE}#ATTENDANCE",
        scope_programmes="M.Tech CSE", scope_batches="2025+"))


def help_desk_faq():
    doc = pymupdf.open()
    code, title = "DTU-MOCK-FAQ-2026", "Mock help-desk FAQ: M.Tech CSE"
    page = mock_page(doc, title, code, "15 September 2026")
    put(page, 215, "Frequently asked questions", size=17, bold=True)
    for i, line in enumerate((
            "Q. How much attendance do I need to sit my exams?",
            "A. 65% attendance is enough for exam entry.",
            "",
            "Q. Can I register for placements with one backlog?",
            "A. Ask the training and placement office before registering.")):
        if line:
            put(page, 250 + i * 24, line)
    save(doc, "mock-mtech-helpdesk-faq", dict(
        doc_id=code, title=title + " (synthetic)", authority_level=4, doc_type="faq",
        effective_from="2026-09-15", supersedes="", scope_programmes="M.Tech CSE",
        scope_batches="ALL"))


if __name__ == "__main__":
    attendance_circular()
    help_desk_faq()
    print("Wrote 2 synthetic mock documents to", OUT)
