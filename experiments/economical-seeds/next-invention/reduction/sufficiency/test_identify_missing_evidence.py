"""Independent expected outcomes for the LEI-04 engineering-only candidate."""

from functools import partial
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from identify_missing_evidence import QUESTION, assess, sha256

OBSERVED = "2026-11-27T23:20:00Z"
OLD = "2026-11-26T08:20:00Z"
AS_OF = "2026-11-27T23:40:00Z"
FUTURE = "2026-11-28T00:10:00Z"


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class Fixture:
    def __init__(self, root):
        self.root = root
        self.rows = []

    def add(self, metric, tag, value, *, observed=OBSERVED, unit=None, subject="offline-bench"):
        unit = unit if unit is not None else {"peak_force": "N", "leak_volume": "mL"}.get(metric, "s")
        raw = wire(dict(subject=subject, metric=metric, observed_at=observed, value=value, unit=unit))
        (self.root / (tag + ".json")).write_bytes(raw)
        self.rows.append(dict(id=tag, metric=metric, source="fixture:" + tag,
                              state="observed", observed_at=observed, path=tag + ".json",
                              sha256=sha256(raw), bytes=len(raw)))
        return len(raw)

    def omit(self, metric, tag, state):
        self.rows.append(dict(id=tag, metric=metric, source="fixture:" + tag, state=state))

    def input(self, **overrides):
        manifest = wire({"schema": "seed.synthetic-bench-evidence.v1", "subject": "offline-bench",
                         "evidence": self.rows})
        request = dict(question=QUESTION, subject="offline-bench", as_of=AS_OF, max_age_seconds=3600,
                       max_payload_bytes=1024, manifest_sha256=sha256(manifest))
        request.update(overrides)
        return request, manifest

    def run(self, **overrides):
        request, manifest = self.input(**overrides)
        return assess(request, manifest, self.root)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.fixture = Fixture(Path(directory.name))

    def test_healthy_zero_duplicate_and_unrelated_unread(self):
        f = self.fixture
        first = f.add("peak_force", "a-force", 13)
        f.add("peak_force", "b-duplicate", 13)
        second = f.add("leak_volume", "c-zero", 0)
        f.add("unrelated_cycle", "d-unneeded", 80)
        for ignored in ("b-duplicate", "d-unneeded"):
            (f.root / (ignored + ".json")).unlink()
        result = f.run()
        self.assertEqual(result["status"], "evidence_sufficient")
        self.assertEqual([row["status"] for row in result["predicates"]], ["supported", "supported"])
        self.assertEqual(result["predicates"][1]["measured_value"], 0)
        self.assertEqual(result["resources"]["payload_reads"], 2)
        self.assertEqual(result["resources"]["payload_bytes"], first + second)
        self.assertEqual(result["resources"]["ignored_index_rows"], 1)
        self.assertEqual(result["predicates"][0]["witnesses"][1]["state"], "duplicate_unread")

    def test_limit_failure_is_known_not_missing(self):
        f = self.fixture
        f.add("peak_force", "valid-force", 11)
        f.add("leak_volume", "wet", 4)
        result = f.run()
        self.assertEqual(result["status"], "evidence_sufficient")
        self.assertEqual([r["status"] for r in result["predicates"]], ["contradicted", "contradicted"])

    def test_omitted_evidence_remains_distinct_and_skips_unneeded_payloads(self):
        f = self.fixture
        f.add("peak_force", "verified-if-needed", 13)
        for state in ("missing", "unsearched", "withheld"):
            f.omit("peak_force", state, state)
        f.omit("leak_volume", "no-leak-note", "missing")
        with patch("pathlib.Path.open", side_effect=AssertionError("Unnecessary payload open")):
            result = f.run()
        self.assertEqual(result["status"], "additional_evidence_required")
        first = result["predicates"][0]
        self.assertEqual({row["state"] for row in first["unresolved"]}, {"missing", "unsearched", "withheld"})
        self.assertEqual(first["deferred_ids"], ["verified-if-needed"])
        self.assertEqual(result["resources"]["payload_reads"], 0)

    def test_stale_and_future_excluded_without_reading(self):
        f = self.fixture
        f.add("peak_force", "old", 15, observed=OLD)
        f.add("leak_volume", "future", 0, observed=FUTURE)
        with patch("pathlib.Path.open", side_effect=AssertionError("Opened ineligible bytes")):
            result = f.run()
        self.assertEqual([r["witnesses"][0]["state"] for r in result["predicates"]], ["stale", "future"])
        self.assertEqual([r["status"] for r in result["predicates"]], ["unknown", "unknown"])

    def test_age_boundary_is_inclusive(self):
        f = self.fixture
        f.add("peak_force", "one", 12)
        f.add("leak_volume", "two", 3)
        self.assertEqual(f.run(max_age_seconds=1200)["status"], "evidence_sufficient")
        self.assertEqual(f.run(max_age_seconds=1199)["status"], "additional_evidence_required")

    def test_fresh_evidence_suffices_even_when_retired_observation_differs(self):
        f = self.fixture
        f.add("peak_force", "a-retired", 11, observed=OLD)
        f.add("peak_force", "b-current", 12)
        f.add("leak_volume", "c-current", 3)
        result = f.run()
        self.assertEqual(result["status"], "evidence_sufficient")
        self.assertEqual(result["resources"]["payload_reads"], 2)

    def test_conflict_stops_after_two_witnesses_and_defers_third(self):
        f = self.fixture
        f.add("peak_force", "a-source", 12)
        f.add("peak_force", "b-source", 14)
        f.add("peak_force", "c-source", 11)
        f.add("leak_volume", "d-leak", 0)
        real_open = Path.open
        def targeted_open(path, *args, **kwargs):
            if path.name == "c-source.json":
                raise AssertionError("Read after conflict already established")
            return real_open(path, *args, **kwargs)
        with patch("pathlib.Path.open", targeted_open):
            result = f.run()
        first = result["predicates"][0]
        self.assertEqual(first["status"], "unknown")
        self.assertEqual(first["unresolved"], [{"state": "conflicting", "ids": ["a-source", "b-source"]}])
        self.assertEqual(first["deferred_ids"], ["c-source"])
        self.assertEqual(result["resources"]["payload_reads"], 3)

    def test_same_length_corruption_refuses_claim_but_charges_bytes(self):
        f = self.fixture
        size = f.add("peak_force", "changed", 13)
        path = f.root / "changed.json"
        path.write_bytes(path.read_bytes().replace(b"13", b"18"))
        result = f.run()
        row = result["predicates"][0]
        self.assertEqual(row["status"], "unknown")
        self.assertEqual(row["unresolved"][0]["state"], "corrupted")
        self.assertEqual(result["resources"]["payload_bytes"], size)

    def test_unrecoverable_payload_defers_other_independent_claims(self):
        f = self.fixture
        f.add("peak_force", "a-corrupted", 13)
        f.add("peak_force", "b-deferred", 14)
        (f.root / "a-corrupted.json").write_bytes(b"truncated")
        with patch("pathlib.Path.open", side_effect=AssertionError("Opened a deferred payload")):
            result = f.run()
        row = result["predicates"][0]
        self.assertEqual(row["stop"], "resolve_required_payloads")
        self.assertEqual(row["deferred_ids"], ["b-deferred"])
        self.assertEqual(result["resources"]["payload_reads"], 0)

    def test_corrupted_replica_does_not_dismiss_verified_exact_copy(self):
        f = self.fixture
        f.add("peak_force", "a-bad", 13)
        f.add("peak_force", "b-good", 13)
        (f.root / "a-bad.json").write_bytes(b"truncated")
        result = f.run()
        first = result["predicates"][0]
        self.assertEqual(first["status"], "supported")
        self.assertEqual([w["state"] for w in first["witnesses"]], ["corrupted", "verified"])
        self.assertEqual(result["resources"]["payload_reads"], 1)

    def test_same_pin_different_timestamp_is_not_a_duplicate(self):
        f = self.fixture
        f.add("peak_force", "a-first", 13)
        f.add("peak_force", "b-timestamp-drift", 13)
        f.rows[-1]["observed_at"] = "2026-11-27T23:21:00Z"
        result = f.run()
        self.assertEqual(result["predicates"][0]["status"], "unknown")
        self.assertEqual(result["predicates"][0]["unresolved"][0]["state"], "invalid_payload")

    def test_valid_digest_cannot_cure_wrong_units_or_subject(self):
        f = self.fixture
        f.add("peak_force", "force-kg", 13, unit="kg")
        f.add("leak_volume", "other-bench", 0, subject="different")
        result = f.run()
        self.assertEqual([row["unresolved"][0]["state"] for row in result["predicates"]],
                         ["invalid_payload", "invalid_payload"])

    def test_wrong_index_digest_refuses_before_payload_open(self):
        f = self.fixture
        f.add("peak_force", "valid", 13)
        request, manifest = f.input()
        with patch("pathlib.Path.open", side_effect=AssertionError("Read a corrupt index witness")):
            with self.assertRaisesRegex(ValueError, "differs from the declared pin"):
                assess(request, manifest+b" ", f.root)

    def test_byte_budget_is_hard_cap_and_zero_budget_no_payload_reads(self):
        f = self.fixture
        size = f.add("peak_force", "valid", 13)
        f.add("leak_volume", "zero", 0)
        self.assertEqual(f.run(max_payload_bytes=0)["resources"]["payload_reads"], 0)
        result = f.run(max_payload_bytes=size)
        self.assertEqual(result["resources"]["payload_bytes"], size)
        self.assertEqual(result["predicates"][0]["status"], "supported")
        self.assertEqual(result["predicates"][1]["unresolved"][0]["state"], "budget_exhausted")

    def test_declared_payload_missing_and_locator_escape_refuse(self):
        f = self.fixture
        f.add("peak_force", "gone", 13)
        f.add("leak_volume", "outside", 0)
        (f.root / "gone.json").unlink()
        f.rows[-1]["path"] = "../outside.json"
        result = f.run()
        self.assertEqual([row["unresolved"][0]["state"] for row in result["predicates"]],
                         ["missing", "invalid_locator"])
        self.assertEqual(result["resources"]["payload_reads"], 0)

    def test_duplicate_evidence_id_and_noninteger_budget_refuse(self):
        f = self.fixture
        f.add("peak_force", "force", 13)
        with self.assertRaisesRegex(ValueError, "invalid evidence budget"):
            f.run(max_payload_bytes=True)
        f.rows.append(f.rows[0])
        with self.assertRaisesRegex(ValueError, "Duplicate evidence identity"):
            f.run()

    def test_order_independent_read_plan_after_pinning_manifest(self):
        f = self.fixture
        f.add("peak_force", "force", 13)
        f.add("leak_volume", "leak", 2)
        first = f.run()
        f.rows.reverse()
        second = f.run()
        self.assertNotEqual(first.pop("manifest_sha256"), second.pop("manifest_sha256"))
        self.assertEqual(first, second)

    def test_cli_supported_output_and_digest_drift_refusal(self):
        f = self.fixture
        f.add("peak_force", "force", 13)
        f.add("leak_volume", "leak", 0)
        request, manifest = f.input()
        request_file = f.root / "request.json"
        manifest_file = f.root / "manifest.json"
        request_file.write_bytes(wire(request))
        manifest_file.write_bytes(manifest)
        command = [sys.executable, "-B", str(Path(__file__).with_name("identify_missing_evidence.py")),
                   "--request", str(request_file), "--manifest", str(manifest_file), "--bundle", str(f.root)]
        run = partial(subprocess.run, command, capture_output=True, encoding="utf-8")
        self.assertEqual(json.loads(run(check=True).stdout)["status"], "evidence_sufficient")
        manifest_file.write_bytes(manifest + b" ")
        result = run()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "refused")


if __name__ == "__main__":
    unittest.main()
