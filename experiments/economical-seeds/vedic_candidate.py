"""Shadow-test a candidate VEDIC command against the verified SEED catalogue."""
import argparse
import json
from pathlib import Path

from seed_discover import DEFAULT, discover

COMMAND = "FIND CAPABILITY"
MAX_INPUT_BYTES = 8192


def invoke(words, request, catalogue=DEFAULT):
    normalized = " ".join(words.upper().split())
    if normalized != COMMAND:
        raise ValueError("Command has no candidate binding")
    if not isinstance(request, dict) or set(request) - {"objective", "limit"}:
        raise ValueError("Expected an objective and optional result limit")
    objective = request.get("objective")
    limit = request.get("limit", 3)
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("Expected a non-blank objective")
    if type(limit) is not int or not 1 <= limit <= 5:
        raise ValueError("Limit must be an integer from one to five")
    evidence = discover(catalogue, objective, limit, verified_only=True)
    return {
        "candidate_command": COMMAND,
        "admission": "SHADOW_CANDIDATE",
        "status": evidence["status"],
        "matches": evidence["hits"],
        "metrics": evidence["metrics"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        with args.input.open("rb") as source:
            raw = source.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("Candidate request exceeds the input budget")
        print(json.dumps(invoke(args.command, json.loads(raw), args.catalogue), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
