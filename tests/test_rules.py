import hashlib
import json
import unittest
from contextlib import closing

from backend.db import connect, initialize
from backend.documents import Chunk, Page, Source
from backend.rules import exceptions, extract_rules, resolve

BASE = dict(issuer="Test office", version="1.0", effective_to="", provenance="test",
            retrieved_on="2026-12-21", synthetic="Y", scope_programmes="ALL", scope_batches="ALL")


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(connect(":memory:")))
        initialize(self.db)
        self.sources = {}

    def add(self, doc_id, level, doc_type, day, clauses, supersedes=""):
        """Publish one single-page document whose clauses become one chunk each."""
        source = Source(doc_id=doc_id, title=doc_id, authority_level=level, doc_type=doc_type,
                        effective_from=day, supersedes=supersedes, **BASE)
        text = "\n".join(clauses.values())
        chunks, start = [], 0
        for section, clause in clauses.items():
            span = dict(page=1, start=start, end=start + len(clause))
            cid = hashlib.sha256(f"{doc_id}:{section}".encode()).hexdigest()
            chunks.append(Chunk(cid, section, clause, clause, [span]))
            start += len(clause) + 1
        with self.db:
            self.db.execute("INSERT INTO sources VALUES (?,?)", (doc_id, source.model_dump_json()))
            self.db.execute("INSERT INTO pages VALUES (?,1,'1',?,0)", (doc_id, text))
            self.db.executemany("INSERT INTO passages VALUES (?,?,?,?,?,?,?)", [
                (c.chunk_id, doc_id, 1, c.section, c.original, c.search, json.dumps(c.spans))
                for c in chunks])
            reviews = extract_rules(self.db, source, [Page(1, "1", text)], chunks)
        self.sources[doc_id] = source
        return reviews

    def test_condonation_clause_does_not_block_the_threshold(self):
        reviews = self.add("REG", 1, "regulation", "2024-07-01", {
            "7.2": "7.2 Minimum attendance for exam entry is 75%.",
            "6.1": "6.1 Condonation of attendance shortfall\nSubject to clause 6.2, the Dean "
                   "may condone an attendance shortfall of up to 10 percentage points."})
        rule, _, reason = resolve(self.db, self.sources)
        self.assertEqual((rule["rule_id"], rule["value"]), ("REG#7.2", "75"), reason)
        self.assertEqual([(e["doc_id"], e["section"]) for e in exceptions(self.db, self.sources)],
                         [("REG", "6.1")])
        self.assertEqual([r["section"] for r in reviews], ["6.1"])

    def test_amendment_wins_while_exception_is_still_reported(self):
        self.add("REG", 1, "regulation", "2024-07-01", {
            "7.2": "7.2 Minimum attendance for exam entry is 75%.",
            "6.1": "6.1 The Dean may condone an attendance shortfall of up to 10 percentage points."})
        self.add("CIRC", 2, "circular", "2026-08-01",
                 {"1.1": "1.1 Minimum attendance for exam entry is 80%."}, supersedes="REG#7.2")
        rule, _, _ = resolve(self.db, self.sources)
        self.assertEqual((rule["rule_id"], rule["value"]), ("CIRC#1.1", "80"))
        self.assertEqual(len(exceptions(self.db, self.sources)), 1)

    def test_superseded_exception_is_not_reported(self):
        self.add("REG", 1, "regulation", "2024-07-01", {
            "7.2": "7.2 Minimum attendance for exam entry is 75%.",
            "6.1": "6.1 The Dean may condone an attendance shortfall of up to 10 percentage points."})
        self.add("CIRC", 2, "circular", "2026-08-01",
                 {"1": "1 Condonation under clause 6.1 is withdrawn."}, supersedes="REG#6.1")
        self.assertEqual(exceptions(self.db, self.sources), [])
        self.assertEqual(resolve(self.db, self.sources)[0]["rule_id"], "REG#7.2")

    def test_threshold_with_inline_exception_still_needs_review(self):
        self.add("REG", 1, "regulation", "2024-07-01", {
            "7.2": "7.2 Minimum attendance for exam entry is 75%, except as provided by the Dean."})
        rule, _, reason = resolve(self.db, self.sources)
        self.assertIsNone(rule)
        self.assertIn("manual review", reason)


if __name__ == "__main__":
    unittest.main()
