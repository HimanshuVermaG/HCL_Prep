PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS students (
    student_id TEXT PRIMARY KEY CHECK(student_id GLOB 'S[0-9][0-9][0-9][0-9]'),
    full_name TEXT NOT NULL CHECK(length(trim(full_name)) > 0),
    programme TEXT NOT NULL CHECK(length(trim(programme)) > 0),
    batch_year INTEGER NOT NULL CHECK(batch_year BETWEEN 1000 AND 9999),
    current_semester INTEGER NOT NULL CHECK(current_semester BETWEEN 1 AND 10),
    cgpa REAL NOT NULL CHECK(cgpa BETWEEN 0 AND 10),
    active_backlogs INTEGER NOT NULL CHECK(active_backlogs >= 0)
) STRICT;

CREATE TABLE IF NOT EXISTS courses (
    course_code TEXT PRIMARY KEY CHECK(length(trim(course_code)) > 0),
    course_name TEXT NOT NULL CHECK(length(trim(course_name)) > 0),
    programme TEXT NOT NULL CHECK(length(trim(programme)) > 0),
    semester INTEGER NOT NULL CHECK(semester BETWEEN 1 AND 10),
    credits INTEGER NOT NULL CHECK(credits >= 0)
) STRICT;

CREATE TABLE IF NOT EXISTS attendance (
    student_id TEXT NOT NULL REFERENCES students(student_id),
    course_code TEXT NOT NULL REFERENCES courses(course_code),
    classes_held INTEGER NOT NULL CHECK(classes_held > 0),
    classes_attended INTEGER NOT NULL CHECK(classes_attended BETWEEN 0 AND classes_held),
    PRIMARY KEY(student_id, course_code)
) STRICT;

CREATE TABLE IF NOT EXISTS results (
    student_id TEXT NOT NULL REFERENCES students(student_id),
    course_code TEXT NOT NULL REFERENCES courses(course_code),
    exam_session TEXT NOT NULL CHECK(length(trim(exam_session)) > 0),
    exam_type TEXT NOT NULL CHECK(exam_type IN ('REGULAR','SUPPLEMENTARY')),
    internal_marks INTEGER NOT NULL CHECK(internal_marks BETWEEN 0 AND max_marks),
    external_marks INTEGER NOT NULL CHECK(external_marks BETWEEN 0 AND max_marks),
    total_marks INTEGER NOT NULL CHECK(total_marks BETWEEN 0 AND max_marks),
    max_marks INTEGER NOT NULL CHECK(max_marks > 0),
    result TEXT NOT NULL CHECK(result IN ('PASS','FAIL','ABSENT','DETAINED')),
    CHECK(total_marks = internal_marks + external_marks),
    PRIMARY KEY(student_id, course_code, exam_session, exam_type)
) STRICT;

-- Document ingestion owns these tables. Student imports never write here.
CREATE TABLE IF NOT EXISTS sources (
    doc_id TEXT PRIMARY KEY,
    metadata TEXT NOT NULL CHECK(json_valid(metadata))
) STRICT;

CREATE TABLE IF NOT EXISTS rule_registry (
    rule_id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    parameter TEXT NOT NULL,
    operator TEXT NOT NULL,
    value TEXT NOT NULL,
    scope_programmes TEXT NOT NULL,
    scope_batches TEXT NOT NULL,
    effective_from TEXT NOT NULL CHECK(date(effective_from) IS effective_from),
    effective_to TEXT CHECK(effective_to IS NULL OR effective_to = '' OR
        (date(effective_to) IS effective_to AND effective_to >= effective_from)),
    source_doc_id TEXT NOT NULL REFERENCES sources(doc_id),
    source_section TEXT NOT NULL CHECK(length(trim(source_section)) > 0)
) STRICT;

-- Staging is separate from published sources. Only the final transaction inserts a source.
CREATE TABLE IF NOT EXISTS uploads (
    doc_id TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','failed','ready')),
    media_type TEXT NOT NULL,
    content BLOB,
    error TEXT,
    CHECK(status <> 'ready' OR content IS NOT NULL)
) STRICT;

CREATE TABLE IF NOT EXISTS pages (
    doc_id TEXT NOT NULL REFERENCES sources(doc_id),
    page INTEGER NOT NULL CHECK(page >= 1),
    printed_label TEXT NOT NULL,
    original_text TEXT NOT NULL,
    ocr INTEGER NOT NULL CHECK(ocr IN (0,1)),
    PRIMARY KEY(doc_id,page)
) STRICT;

CREATE TABLE IF NOT EXISTS passages (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES sources(doc_id),
    page INTEGER NOT NULL,
    section TEXT NOT NULL,
    original_text TEXT NOT NULL,
    search_text TEXT NOT NULL,
    spans TEXT NOT NULL CHECK(json_valid(spans)),
    FOREIGN KEY(doc_id,page) REFERENCES pages(doc_id,page)
) STRICT;
CREATE INDEX IF NOT EXISTS passages_doc_page ON passages(doc_id,page);

CREATE TABLE IF NOT EXISTS rule_evidence (
    chunk_id TEXT PRIMARY KEY REFERENCES passages(chunk_id),
    rule_id TEXT UNIQUE REFERENCES rule_registry(rule_id),
    parameter TEXT NOT NULL,
    quote TEXT NOT NULL,
    review_reason TEXT,
    CHECK((rule_id IS NULL) <> (review_reason IS NULL))
) STRICT;

CREATE TABLE IF NOT EXISTS audits (
    trace_id TEXT PRIMARY KEY,
    record TEXT NOT NULL CHECK(json_valid(record))
) STRICT;
