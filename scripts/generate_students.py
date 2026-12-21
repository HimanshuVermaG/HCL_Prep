"""Generate structured, fictional cohort profiles locally or replay recorded calls."""
import argparse
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MODEL = "qwen2.5:3b-instruct"
HOST = "http://127.0.0.1:11434/api"
PLAN = json.loads((ROOT / "data/synthetic_scenarios.json").read_text())


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(pattern=r"^[A-Z][a-z]{2,11} [A-Z][a-z]{2,12}$")
    cgpa_hundredths: int
    attended: list[int] = Field(min_length=3, max_length=3)
    internal: list[int] = Field(min_length=3, max_length=3)
    external: list[int] = Field(min_length=3, max_length=3)


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    students: list[Profile] = Field(min_length=8, max_length=8)


def request_json(path, payload=None):
    req = Request(HOST + path, data=json.dumps(payload).encode() if payload else None,
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=240) as response:
        return json.load(response)


def cohorts():
    for programme, courses in PLAN["courses"].items():
        for year in PLAN["programmes"][programme]["batches"]:
            yield programme, year, courses


def payload_for(index, programme, year, courses, attempt):
    start = 1001 + index * 8
    semester = PLAN["programmes"][programme]["semester"]
    prompt = f"""Create exactly eight entirely fictional student profiles for a university software test.
Programme {programme}, admission year {year}, semester {semester} results. Rows in order S{start} through S{start+7}.
Use two words for every invented full name, e.g. "Nira Velden". Use different fictional given and family names. Never use actual student records.
Given name initials in row order: {"ABCDEFGH" if index%2==0 else "IJKLMNOP"}. Create entirely new surnames starting with {"RSTV"[index]}.
An example of a strong student profile: {{"name":"Lina Talven","cgpa_hundredths":862,"attended":[37,36,38],"internal":[26,24,25],"external":[60,52,61]}}. Do not copy.
Use integer cgpa_hundredths between 510 and 975 (825 means 8.25). Vary student performance.
Each of attended, internal and external must be an array of exactly three integers in this course order: {json.dumps(courses)}.
Attendance is classes attended out of 40, usually 30 to 40. Internal is 0 to 30 and external is 0 to 70.
Use varied plausible marks. Most students should pass (at least 40 total). Vary numbers independently by course.
Plan these first-course cases in row order: 30 attended, 29 attended, 39 total, absent (external 0), detained (low attendance, external 0), two failed courses, 700 CGPA hundredths, failed then supplementary.
Python assigns IDs and guarantees edge cases, computes totals, status and backlogs. Return JSON only."""
    if attempt:
        prompt += "\nThe last response failed structural checks. Supply eight complete profiles with three values per array."
    return dict(model=MODEL, messages=[dict(role="user", content=prompt)], stream=False,
                format=Batch.model_json_schema(), keep_alive="1m",
                options=dict(temperature=0.78, seed=4140 + index*10 + attempt,
                             num_ctx=4096, num_predict=1900))


def profiles(folder, replay):
    if not replay:
        folder.mkdir(parents=True, exist_ok=True)
        digest = next(m["digest"] for m in request_json("/tags")["models"] if m["name"] == MODEL)
    for i, (programme, year, courses) in enumerate(cohorts()):
        for attempt in range(3):
            file = folder / f"batch{i+1}-attempt{attempt+1}.json"
            payload = payload_for(i, programme, year, courses, attempt)
            if replay or file.exists():
                # Existing records are reused, never overwritten. Only missing batches call the model.
                record = json.loads(file.read_text())
                if record["request"] != payload:
                    raise ValueError(f"Recorded prompt or schema differs in {file.name}")
            else:
                print(f"Generating {programme} {year}, attempt {attempt+1}", flush=True)
                result = request_json("/chat", payload)
                record = dict(request=payload, model_digest=digest, response=result["message"]["content"],
                              tokens=result["eval_count"], created_at=result["created_at"])
                file.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
            try:
                rows = Batch.model_validate_json(record["response"]).students
                if any(len(row.name.split()) < 2 or not row.name.replace(' ', '').isalpha() for row in rows):
                    raise ValueError("Expected alphabetic fictional full names")
            except (ValidationError, ValueError) as exc:
                print(file.name, "rejected:", str(exc)[:180], flush=True)
                continue
            yield from rows
            break
        else:
            raise ValueError("Failed to obtain eight valid profiles in three calls")


def assemble(profiles):
    """Expand compact model rows. Apply test scenarios before deriving outcomes."""
    import random
    from backend.db import TABLES

    rng = random.Random(4140)
    tables = {name: [] for name in TABLES}
    held = PLAN["classes_held"]
    cutoff, remainder = divmod(held * PLAN["attendance_percent"], 100)
    if remainder:
        raise ValueError("Choose a whole class count for the exact threshold scenario")
    minimum = PLAN["pass_marks"]
    maximum = PLAN["max_marks"]
    names = set()
    for programme, catalogue in PLAN["courses"].items():
        for code, title in catalogue.items():
            tables["courses"].append((code, title, programme, PLAN["programmes"][programme]["semester"], 4))
    for group, (programme, year, catalogue) in enumerate(cohorts()):
        info = PLAN["programmes"][programme]
        session = year + info["semester"] // 2
        for slot in range(8):
            index = group * 8 + slot
            row = profiles[index]
            sid = f"S{1001 + index}"
            # Editorial corrections to ambiguous given names in the recorded responses.
            name = {"Jew Kaelin": "Jev Kaelin", "Johk Vethin": "Jonah Vethin",
                    "Kolv Kornin": "Kolya Kornin"}.get(row.name, row.name)
            if name.casefold() in names:
                name += f" Demo{index + 1}"
            names.add(name.casefold())
            cgpa = min(1000, max(0, row.cgpa_hundredths)) / 100
            if slot == 6:
                cgpa = PLAN["placement_cgpa"]
            backlogs = 0
            for j, code in enumerate(catalogue):
                attended = min(held, max(cutoff, row.attended[j]))
                if j == 0:
                    attended = {0: cutoff, 1: cutoff - 1, 4: cutoff - 5}.get(slot, attended)
                tables["attendance"].append((sid, code, held, attended))

                internal = min(30, max(0, row.internal[j]))
                external = min(70, max(0, row.external[j]))
                if attended < cutoff:
                    status, external = "DETAINED", 0
                elif slot == 3 and j == 0:
                    status, external = "ABSENT", 0
                elif (j == 0 and slot in (2, 7)) or (slot == 5 and j < 2):
                    total = minimum - (1 if slot == 2 else rng.randint(2, 9))
                    external = total - internal
                    status = "FAIL"
                else:
                    if slot == 0 and j == 0:
                        external = minimum - internal
                    elif internal + external < minimum:
                        external = rng.randint(minimum - internal, 70)
                    status = "PASS"
                tables["results"].append((sid, code, f"{session}-MAY", "REGULAR", internal,
                                          external, internal + external, maximum, status))
                if j == 0 and slot == 7:
                    external = rng.randint(minimum - internal, 70)
                    tables["results"].append((sid, code, f"{session}-JUL", "SUPPLEMENTARY",
                                              internal, external, internal + external, maximum, "PASS"))
                elif status != "PASS":
                    backlogs += 1
            # Snapshot in the autumn 2026 term, capped at the programme's final semester.
            semester = min(2*(2026-year)+1, info["semesters_total"])
            tables["students"].append((sid, name, programme, year, semester, cgpa, backlogs))
    return tables


def write_csv(tables, folder):
    import csv
    from contextlib import closing
    from backend.db import columns, connect, initialize
    folder.mkdir(parents=True, exist_ok=True)
    with closing(connect(":memory:")) as db:
        initialize(db)
        for name, rows in tables.items():
            with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(columns(db, name))
                writer.writerows(rows)
            print(name, len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data/synthetic")
    parser.add_argument("--records", type=Path, default=ROOT / "prompts")
    parser.add_argument("--replay", action="store_true", help="Use recorded responses offline")
    args = parser.parse_args()
    write_csv(assemble(list(profiles(args.records, args.replay))), args.out)
