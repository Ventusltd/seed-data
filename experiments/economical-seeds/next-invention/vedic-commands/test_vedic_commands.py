"""Independent expected-outcome and refusal fixtures for the command adapter."""

import copy
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from vedic_commands import COMPOSE, VERIFY, PACKAGE, Refusal, invoke, sha256, unique_fields

SEED = Path(os.environ["SEED_EXPERIMENT_ROOT"]).resolve()
sys.path.insert(0, str(SEED))
sys.path.insert(0, str(SEED / "next-compose"))
from fixture import MECHANISM, SCOPE, make_fixture
from seed_discover import base_catalogue, initialize


class VedicCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.catalogue = Path(scratch.name) / "catalogue.sqlite"
        instrument = json.loads((SEED / "next-compose/instrument.json").read_bytes())
        initialize(cls.catalogue, [*base_catalogue(), instrument])

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.bundle = Path(scratch.name)
        before, left, after, right, database = make_fixture(self.bundle, alternate_mechanism=True)
        self.request = {
            "composition": "compare-captured-state",
            "components": ["audit-captured-source", "capture-evidence"],
            "inputs": {
                "before_capture": before.name,
                "before_index": {"path": left.name, "sha256": sha256(left.read_bytes())},
                "after_capture": after.name,
                "after_index": {"path": right.name, "sha256": sha256(right.read_bytes())},
                "database": database.name,
            },
            "scope_url": SCOPE,
            "mechanism_url": MECHANISM,
            "max_payload_bytes": 65536,
            "max_witnesses": 2,
            "proof_scope": "selected-payloads",
        }

    def call(self, command, request=None, *, catalogue=None, seed=None):
        return invoke(command, self.request if request is None else request,
                      catalogue=catalogue or self.catalogue, bundle=self.bundle,
                      seed_root=seed or SEED)

    def change_stable_unselected_bytes(self):
        path = self.bundle / "before.txt"
        record = next(row for row in json.loads((self.bundle / "before.json").read_bytes())["records"]
                      if row["url"] == SCOPE + "stable.json")
        with path.open("r+b") as stream:
            stream.seek(record["byte_start"])
            stream.write(b"!")

    def test_compose_finds_exact_changes_and_changed_tablets(self):
        result = self.call("  compose\tinstruments ")
        proof = result["receipt"]["result"]["evidence"]
        self.assertEqual(result["admission"], "SHADOW_CANDIDATE")
        self.assertEqual(proof["counts"], {
            "identical": 1, "changed": 1, "before_only": 1, "after_only": 1, "unread": 1,
        })
        self.assertEqual(proof["mechanism"]["before"]["tablet"], 7740)
        self.assertEqual(proof["mechanism"]["after"]["tablet"], 7741)
        self.assertFalse(proof["mechanism"]["same_source"])
        self.assertEqual(len(proof["witnesses"]), 2)
        self.assertEqual(proof["deferred_witnesses"], 1)
        self.assertFalse(result["receipt"]["result"]["full_inputs_rehashed"])

    def test_verify_matches_deterministic_receipt_digest(self):
        result = self.call(COMPOSE)
        verified = self.call(VERIFY, dict(self.request, expected_result_sha256=result["result_sha256"]))
        self.assertEqual(verified["status"], "verified_replay")
        self.assertEqual(verified["result_sha256"], result["result_sha256"])
        self.assertEqual(verified["receipt"], result["receipt"])

    def test_verify_refuses_tampered_result_digest(self):
        with self.assertRaisesRegex(Refusal, "differs from the replay"):
            self.call(VERIFY, dict(self.request, expected_result_sha256="f"*64))

    def test_scope_boundary_for_unselected_payload(self):
        selected = self.call(COMPOSE)
        whole_input_request = dict(self.request, proof_scope="whole-inputs")
        whole = self.call(COMPOSE, whole_input_request)
        self.assertTrue(whole["receipt"]["result"]["full_inputs_rehashed"])
        self.assertNotEqual(selected["result_sha256"], whole["result_sha256"])
        self.change_stable_unselected_bytes()
        self.assertEqual(self.call(COMPOSE)["result_sha256"], selected["result_sha256"])
        with self.assertRaisesRegex(Refusal, "refused the inputs"):
            self.call(VERIFY, dict(whole_input_request, expected_result_sha256=whole["result_sha256"]))

    def test_invalid_commands_components_and_units_stop_before_access(self):
        cases = [
            ("RUN ARBITRARY", self.request),
            (COMPOSE, dict(self.request, components=["replay", "capture-evidence"])),
            (COMPOSE, dict(self.request, components=list(reversed(self.request["components"])))),
            (COMPOSE, dict(self.request, max_payload_bytes=True)),
            (COMPOSE, dict(self.request, max_payload_bytes="64 KiB")),
            (COMPOSE, dict(self.request, max_witnesses=-1)),
            (COMPOSE, dict(self.request, scope_url="https://user@example.invalid/history/")),
            (COMPOSE, dict(self.request, proof_scope="everything")),
        ]
        with patch("vedic_commands.check_contracts", side_effect=AssertionError("Opened the catalogue")):
            for command, request in cases:
                with self.subTest(command=command, changes=request.keys()), self.assertRaises(Refusal):
                    self.call(command, request)

    def test_rejects_dependency_graph_tamper(self):
        altered = self.bundle / "catalogue.sqlite"
        shutil.copyfile(self.catalogue, altered)
        with closing(sqlite3.connect(altered)) as db:
            db.execute("delete from dependency where owner='audit-captured-source' and component='replay'")
            db.commit()
        with self.assertRaisesRegex(Refusal, "dependency closure changed"):
            self.call(COMPOSE, catalogue=altered)

    def test_rejects_source_package_tamper(self):
        copied = self.bundle / "seed"
        for relative in PACKAGE:
            file = copied / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SEED / relative, file)
        (copied / "history.py").write_bytes(b"raise AssertionError('Unexpected execution')")
        with self.assertRaisesRegex(Refusal, "source identity changed"):
            self.call(COMPOSE, seed=copied)

    def test_rejects_index_drift_before_replay(self):
        path = self.bundle / "after.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaisesRegex(Refusal, "Pinned input identity"):
            self.call(COMPOSE)

    def test_rejects_parent_escape_and_too_small_budget(self):
        escaped = copy.deepcopy(self.request)
        escaped["inputs"]["database"] = "../outside.sqlite"
        with self.assertRaisesRegex(Refusal, "escapes the supplied bundle"):
            self.call(COMPOSE, escaped)
        with self.assertRaisesRegex(Refusal, "refused the inputs"):
            self.call(COMPOSE, dict(self.request, max_payload_bytes=1))

    def test_cli_check_and_structured_refusal(self):
        root = Path(__file__).resolve().parent
        path = self.bundle / "request.json"
        path.write_text(json.dumps(self.request), encoding="utf-8")
        args = [sys.executable, "-B", str(root / "vedic_commands.py"), COMPOSE,
                "--input", str(path), "--bundle", str(self.bundle),
                "--catalogue", str(self.catalogue), "--seed-root", str(SEED)]
        result = subprocess.run(args, capture_output=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(result.stdout)["result_sha256"], self.call(COMPOSE)["result_sha256"])
        path.write_text('{"composition": 1, "composition": 2}', encoding="utf-8")
        refused = subprocess.run(args, capture_output=True, encoding="utf-8")
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(json.loads(refused.stdout)["reason"], "Duplicate JSON field")

    def test_duplicate_json_fields_refuse(self):
        with self.assertRaisesRegex(Refusal, "Duplicate JSON field"):
            json.loads('{"request": 1, "request": 2}', object_pairs_hook=unique_fields)


if __name__ == "__main__":
    unittest.main()
