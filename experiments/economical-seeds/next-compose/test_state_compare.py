import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from fixture import CODE, MECHANISM, SCOPE, make_fixture
from state_compare import compare
from state_compare_baseline import compare as direct


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.inputs = make_fixture(Path(self.temp.name))

    def replace_index(self, edit):
        index = self.inputs[1]
        document = json.loads(index.read_text(encoding="utf-8"))
        edit(document)
        index.write_text(json.dumps(document), encoding="utf-8")

    def test_equal_outputs_and_verified_mechanism(self):
        args = (*self.inputs, SCOPE, MECHANISM, 3, 500)
        result, usage = compare(*args)
        self.assertEqual((result, usage), direct(*args))
        self.assertEqual(result["counts"], dict(identical=1, changed=1, before_only=1, after_only=1, unread=1))
        self.assertEqual(result["mechanism"]["before"]["tablet"], 7740)
        self.assertTrue(result["mechanism"]["same_source"])
        self.assertTrue(result["mechanism"]["after"]["scope_literal"])
        self.assertEqual(usage["payload_bytes"], 3*len(CODE)+12)
        self.assertEqual(len(result["witnesses"]), 3)

    def test_attribution_tracks_replaced_mechanism(self):
        with TemporaryDirectory() as folder:
            inputs = make_fixture(Path(folder), alternate_mechanism=True)
            args = (*inputs, SCOPE, MECHANISM, 2, 500)
            proof, stats = compare(*args)
            self.assertEqual((proof, stats), direct(*args))
            self.assertEqual(proof["mechanism"]["before"]["tablet"], 7740)
            self.assertEqual(proof["mechanism"]["after"]["tablet"], 7741)
            self.assertFalse(proof["mechanism"]["same_source"])

    def test_metadata_only_zero_payload(self):
        result, usage = compare(*self.inputs, SCOPE, limit=0, byte_budget=0)
        self.assertEqual(usage["payload_bytes"], 0)
        self.assertEqual(usage["sqlite_queries"], 0)
        self.assertEqual(result["deferred_witnesses"], 3)

    def test_duplicate_exact_url(self):
        self.replace_index(lambda d:d["records"].append(d["records"][0]))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            compare(*self.inputs, SCOPE)

    def test_database_identity_mismatch(self):
        self.replace_index(lambda d:d.update(database_sha256="f"*64))
        with self.assertRaisesRegex(ValueError, "database identity"):
            compare(*self.inputs, SCOPE)

    def test_selected_corrupted_bytes(self):
        before, index = self.inputs[:2]
        data = json.loads(index.read_text())
        target = next(r for r in data["records"] if r["url"]==SCOPE+"before.json")
        with before.open("r+b") as f:
            f.seek(target["byte_start"])
            f.write(b"!")
        with self.assertRaisesRegex(ValueError, "differs"):
            compare(*self.inputs, SCOPE)

    def test_historical_corruption_refused(self):
        with closing(sqlite3.connect(self.inputs[-1])) as db:
            with db:
                db.execute("update line set text=? where n=9", (b"x",))
        with self.assertRaisesRegex(ValueError, "tablet integrity"):
            compare(*self.inputs, SCOPE, MECHANISM)

    def test_metadata_malformed_range(self):
        self.replace_index(lambda d:d["records"][0].update(byte_start=d["bytes"]+1))
        with self.assertRaisesRegex(ValueError, "malformed"):
            compare(*self.inputs, SCOPE)

    def test_requested_mechanism_exceeds_budget(self):
        with self.assertRaisesRegex(ValueError, "budget"):
            compare(*self.inputs, SCOPE, MECHANISM, byte_budget=1)


if __name__ == "__main__":
    unittest.main()

