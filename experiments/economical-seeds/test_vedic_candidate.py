"""Check one draft command with no estate, network or model inputs."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from seed_discover import base_catalogue, initialize
from vedic_candidate import invoke


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.catalogue = Path(scratch.name) / "catalogue.sqlite"
        initialize(cls.catalogue, list(base_catalogue()))

    def test_single_lookup_returns_evidence_without_opening_a_payload(self):
        objective = "verify a captured component against exact historical source"
        with patch("io.open", side_effect=AssertionError("Candidate opened a payload")):
            result = invoke(" find \t capability ", {"objective": objective, "limit": 1}, self.catalogue)
        self.assertEqual(result["admission"], "SHADOW_CANDIDATE")
        self.assertEqual(result["matches"][0]["id"], "audit-captured-source")
        self.assertEqual(result["metrics"]["inference_calls"], 0)

    def test_unknown_objective_is_empty(self):
        result = invoke("FIND CAPABILITY", {"objective": "predict volcanic eruptions from seismic readings"},
                        self.catalogue)
        self.assertEqual(result["status"], "no_indexed_match")

    def test_unbound_command_and_malformed_contract_refuse_before_querying(self):
        for command, request in [
            ("COMPOSE INSTRUMENTS", {"objective": "audit source"}),
            ("FIND CAPABILITY", {"objective": "audit source", "limit": True}),
            ("FIND CAPABILITY", {"objective": "audit source", "shell": "arbitrary"}),
        ]:
            with self.subTest(command=command, request=request), patch(
                "vedic_candidate.discover", side_effect=AssertionError("Invalid request queried the index")
            ), self.assertRaises(ValueError):
                invoke(command, request, self.catalogue)


if __name__ == "__main__":
    unittest.main()
