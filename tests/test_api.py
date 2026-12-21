import json
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend import main
from backend.db import connect
from backend.ingest import Store
from backend.schemas import NOT_FOUND

META = dict(doc_id="T-FAQ", title="Test FAQ", issuer="Test office", authority_level=4, doc_type="faq",
            version="1.0", effective_from="2026-09-15", effective_to="", supersedes="",
            scope_programmes="ALL", scope_batches="ALL", provenance="test", retrieved_on="2026-12-21",
            synthetic="Y")
TOKENS = {"REVIEWER_TOKEN": "review-secret", "INGEST_TOKEN": "ingest-secret"}


class FakeIndex:
    """Vector store stand-in: these tests never embed text."""
    class collection:
        count = staticmethod(lambda: 0)

    def discard(self, doc_id):
        pass


class Workflow:
    """Records the identity each request was bound to and returns a fixed typed answer."""
    seen = []

    def __init__(self, student_id, response):
        self.student_id, self.response = student_id, response

    def invoke(self, inputs):
        Workflow.seen.append((self.student_id, inputs))
        return {"response": self.response, "audit": {"question_category": "policy", "model": "stub",
                                                     "llm_calls": 0, "tokens": 0, "raw_state": "drop me"}}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, TOKENS))
        self.enterContext(mock.patch.object(main, "OLLAMA_URL", "http://127.0.0.1:9"))  # nothing listens
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.dir / "university.sqlite"
        self.client = self.start()
        Workflow.seen.clear()

    def start(self, response=None):
        main.app.state.store = Store(self.db, index=FakeIndex())
        main.app.state.workflow_factory = (
            None if response is None else lambda student_id: Workflow(student_id, response))
        return self.enterContext(TestClient(main.app))

    def publish(self, meta=META, sha="x"):
        with closing(connect(self.db)) as db, db:
            db.execute("INSERT INTO sources VALUES (?,?)", (meta["doc_id"], json.dumps(meta)))
            db.execute("INSERT INTO uploads VALUES (?,?,'ready','text/plain',x'00',NULL)", (meta["doc_id"], sha))

    def test_identity_in_body_is_rejected(self):
        r = self.client.post("/ask", json={"question": "Check my attendance", "student_id": "S1002"})
        self.assertEqual(r.status_code, 422)

    def test_malformed_header_is_rejected(self):
        r = self.client.post("/ask", json={"question": "hi"}, headers={"X-Student-Id": "1001; DROP"})
        self.assertEqual(r.status_code, 422)

    def test_missing_workflow_is_service_error_with_trace(self):
        r = self.client.post("/ask", json={"question": "What is the attendance rule?"})
        self.assertEqual(r.status_code, 503)
        with closing(connect(self.db)) as db:
            entry = json.loads(db.execute("SELECT record FROM audits").fetchone()[0])
        self.assertEqual(entry["error"], "HTTPException")

    def test_ask_binds_header_identity_and_audits(self):
        client = self.start({"answer": NOT_FOUND, "answer_type": "not_found"})
        r = client.post("/ask", json={"question": "Hostel curfew?", "as_of_date": "2026-10-06"},
                        headers={"X-Student-Id": "S1001"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["answer_type"], body["as_of_date"], body["citations"]),
                         ("not_found", "2026-10-06", []))
        self.assertEqual(Workflow.seen[0][0], "S1001")
        self.assertEqual(Workflow.seen[0][1]["trace_id"], body["trace_id"])

        path = f"/audit/{body['trace_id']}"
        self.assertEqual(client.get(path).status_code, 403)
        self.assertEqual(client.get(path, headers={"X-Reviewer-Token": "wrong"}).status_code, 403)
        self.assertEqual(client.get("/audit/guess", headers={"X-Reviewer-Token": "review-secret"}).status_code, 404)
        # A fresh app instance on the same database still finds the trace.
        entry = self.start().get(path, headers={"X-Reviewer-Token": "review-secret"}).json()
        self.assertEqual((entry["answer_type"], entry["question_category"], entry["llm_calls"]),
                         ("not_found", "policy", 0))
        self.assertNotIn("raw_state", entry)
        self.assertNotIn("S1001", json.dumps(entry))

    def test_trace_ids_are_unique(self):
        client = self.start({"answer": NOT_FOUND, "answer_type": "not_found"})
        ids = {client.post("/ask", json={"question": "x"}).json()["trace_id"] for _ in range(3)}
        self.assertEqual(len(ids), 3)

    def test_inexact_not_found_message_is_not_returned(self):
        client = self.start({"answer": "No idea.", "answer_type": "not_found"})
        self.assertEqual(client.post("/ask", json={"question": "x"}).status_code, 500)

    def test_refusal_with_tool_calls_is_not_returned(self):
        client = self.start({"answer": "No.", "answer_type": "refused",
                             "tools_invoked": [{"tool": "get_attendance"}]})
        self.assertEqual(client.post("/ask", json={"question": "x"}).status_code, 500)

    def test_sources_lists_published_metadata(self):
        self.publish()
        self.assertEqual(self.client.get("/sources").json(), [META])

    def test_ingest_needs_token(self):
        r = self.client.post("/ingest", files={"file": ("a.txt", b"text")}, data={"metadata": json.dumps(META)})
        self.assertEqual(r.status_code, 403)

    def test_ingest_rejects_bad_metadata_and_file(self):
        auth = {"X-Ingest-Token": "ingest-secret"}
        bad = self.client.post("/ingest", headers=auth, files={"file": ("a.txt", b"text")},
                               data={"metadata": json.dumps({**META, "authority_level": 1})})
        self.assertEqual(bad.status_code, 422)
        binary = self.client.post("/ingest", headers=auth, files={"file": ("a.bin", b"\x00\x01\x02")},
                                  data={"metadata": json.dumps(META)})
        self.assertEqual(binary.status_code, 422)
        self.assertEqual(self.client.get("/sources").json(), [])

    def test_ingest_reused_id_is_conflict(self):
        self.publish(sha="other")
        r = self.client.post("/ingest", headers={"X-Ingest-Token": "ingest-secret"},
                             files={"file": ("a.txt", b"new text")}, data={"metadata": json.dumps(META)})
        self.assertEqual(r.status_code, 409)

    def test_health_reports_each_component(self):
        body = self.client.get("/health").json()
        self.assertEqual({k: body[k] for k in ("api", "sqlite", "vector_store", "llm", "workflow", "status")},
                         dict(api="ok", sqlite="ok", vector_store="ok", llm="unavailable",
                              workflow="not configured", status="degraded"))


if __name__ == "__main__":
    unittest.main()
