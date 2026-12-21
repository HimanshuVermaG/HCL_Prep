"""Render the two fictional Aldermere policy sources used for development (documents/dev)."""
import json
from pathlib import Path

import pymupdf

OUT = Path(__file__).resolve().parents[1] / "documents"
DEV = OUT / "dev"
INK = (0.08, 0.16, 0.25)
TEAL = (0.03, 0.40, 0.38)
PALE = (0.90, 0.96, 0.95)


def put(page, y, text, *, x=48, size=12, bold=False, color=INK):
    font = "hebo" if bold else "helv"
    assert x + pymupdf.get_text_length(text, fontname=font, fontsize=size) < 565
    page.insert_text((x, y), text, fontname=font, fontsize=size, color=color)


def sheet(doc, title, ref, day, number):
    page = doc.new_page(width=612, height=792)
    page.draw_rect((0, 0, 612, 8), fill=TEAL, color=None)
    put(page, 51, "ALDERMERE UNIVERSITY    /    ACADEMIC OFFICE", size=11, bold=True, color=TEAL)
    put(page, 51, f"PAGE   {number}", x=495, size=10, color=TEAL)
    put(page, 110, title, size=27, bold=True)
    put(page, 142, f"{ref}     /     Effective {day}     /     Version 1.0", size=11)
    page.draw_line((48, 165), (564, 165), color=TEAL)
    page.draw_rect((48, 706, 564, 748), fill=PALE, color=None)
    put(page, 732, "SYNTHETIC DOCUMENT    /    FICTIONAL UNIVERSITY    /    TEST USE ONLY",
        size=10, x=66, bold=True, color=TEAL)
    return page


def save(doc, name, code, title, level, day, supersedes="", programme="ALL", batch="ALL",
         *, out=OUT, office=None, doc_type=None):
    pdf = out / (name + ".pdf")
    doc.set_metadata({"title": title, "author": "Aldermere University (fictional)"})
    doc.save(pdf, deflate=True, garbage=4, no_new_id=True)
    doc.close()
    data = dict(doc_id=code, title=title, issuer="Aldermere University (fictional) - " +
                (office or ("Academic Council" if level == 1 else "Registrar")),
                authority_level=level, doc_type=doc_type or ("regulation" if level == 1 else "circular"),
                version="1.0", effective_from=day, effective_to="", supersedes=supersedes,
                scope_programmes=programme, scope_batches=batch,
                provenance=pdf.relative_to(OUT.parent).as_posix(),
                retrieved_on="2026-12-21", synthetic="Y")
    pdf.with_suffix(".json").write_text(json.dumps(data, indent=2) + "\n")


def main():
    DEV.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    title = "Academic regulations"
    page = sheet(doc, title, "DEMO-REG", "1 July 2024", 1)
    put(page, 215, "7.1   Scope", size=17, bold=True)
    put(page, 244, "These regulations cover all programmes and admission batches.")
    put(page, 312, "7.2   Attendance for examination entry", size=17, bold=True)
    put(page, 342, "Minimum attendance for exam entry is 75%.")
    put(page, 372, "Count attended classes separately for each course.")
    put(page, 439, "7.3   Corrections to the class record", size=17, bold=True)
    put(page, 469, "Submit a signed correction request to the course office within five working")
    put(page, 490, "days of publication. Include the course code and disputed class dates.")
    put(page, 520, "If the office is closed on the last day, submit on the next working day.")
    put(page, 612, "Issued by the Academic Council", bold=True, color=TEAL)
    page = sheet(doc, title, "DEMO-REG", "1 July 2024", 2)
    put(page, 224, "8.1   Supplementary examination fees", size=17, bold=True)
    put(page, 257, "The fee applies per course for every semester.")
    for i, line in enumerate(("Programme   |   Semester   |   Fee per course (INR)",
                              "B.Tech CSE    |   All                |   450",
                              "M.Tech CSE    |   All                |   500")):
        page.draw_rect((48, 292+i*48, 564, 340+i*48), fill=PALE if i != 1 else (0.96,0.97,0.98), color=None)
        put(page, 322+i*48, line, x=65, bold=i == 0, color=TEAL if i == 0 else INK)
    put(page, 485, "8.2   Payment receipt", size=17, bold=True)
    put(page, 515, "Attach the receipt to the supplementary examination application.")
    save(doc, "regulations", "DEMO-REG", title, 1, "2024-07-01", out=DEV)

    doc = pymupdf.open()
    title = "Exam entry amendment"
    page = sheet(doc, title, "DEMO-CHANGE", "1 August 2026", 1)
    put(page, 225, "Registrar circular", size=17, bold=True)
    put(page, 260, "This circular replaces section 7.2 of DEMO-REG for B.Tech CSE students")
    put(page, 282, "admitted in 2023 or later. All other clauses remain unchanged.")
    put(page, 368, "1.1   Attendance for examination entry", size=17, bold=True)
    put(page, 402, "Minimum attendance for exam entry is 80%.")
    put(page, 434, "Count attended classes separately for each course.")
    put(page, 610, "Issued by the Registrar", bold=True, color=TEAL)
    save(doc, "amendment", "DEMO-CHANGE", title, 2, "2026-08-01", "DEMO-REG#7.2", "B.Tech CSE", "2023+", out=DEV)


if __name__ == "__main__":
    main()
