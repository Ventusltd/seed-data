"""Exercise two VEDIC command candidates through one published SEED contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

COMPOSE = "COMPOSE INSTRUMENTS"
VERIFY = "VERIFY RESULT"
COMPOSITION = "compare-captured-state"
SEED_REVISION = "153c1159ff58edcb8be5f598c2c78d13c85b6afd"
CONTRACTS = {
    COMPOSITION: ("87a0877863ca38b51b8c879daeb9ad3358285f4ff507642fd2f354d7639f2134",
                  ("audit-captured-source", "capture-evidence")),
    "audit-captured-source": ("cc611a4b79dd7f6fb3d52d411a2610b0f120606a238c057c09b1eb57ced6615a",
                              ("capture-evidence", "replay")),
    "capture-evidence": ("31a984f028c99f767312b691c8642604635c35ab3f5e4df2de9a61329af91cca", ()),
    "replay": ("2561df4438106950ea004a5859aec959f19ca86cc521fa13d9b92f809bc84959", ()),
}
PACKAGE = {
    "next-compose/state_compare.py": "1c5a1b3d74e3adcb372ee37eb5b940bb840d79641b1d6525d2e28f1268df17d1",
    "experiment_b.py": "9b32751fbfbee4fb334add9af8ca24d58ffa0543d86f6d5eed0eff323dc1f21a",
    "history.py": "50fb4abe7dae00e59b82b32a1bf1f68c7eba7d2fa0d651eaf541bdb352783f22",
    "magnets.py": "64726f9618a4f4db132585e56bba4ac2a1a345f147cb55cee9e5272eb689e2e9",
    "teleprint_index.py": "a2d8c749bc009d39d957de1c113ada8fdc041f111a130a22ded1412a7951edb9",
    "economy/b_baseline.py": "720c9c2266bc0304815f8303516c3692143dd3b1e31f48912c7c1045cd5600a3",
}
REQUEST_FIELDS = {
    "composition", "components", "inputs", "scope_url", "mechanism_url",
    "max_payload_bytes", "max_witnesses", "proof_scope",
}
INPUT_FIELDS = {"before_capture", "before_index", "after_capture", "after_index", "database"}
HEX256 = re.compile(r"[0-9a-f]{64}")
MAX_REQUEST = 8192


class Refusal(ValueError):
    """The request did not meet the bounded execution contract."""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def object_with_fields(value, fields, label):
    if not isinstance(value, dict) or value.keys() != fields:
        raise Refusal(f"Unexpected {label} fields")
    return value


def url(value, label):
    if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        raise Refusal(f"{label} must be an HTTPS resource identifier")
    try:
        parts = urlsplit(value)
        parts.port
    except ValueError as error:
        raise Refusal(f"Invalid {label}") from error
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.fragment):
        raise Refusal(f"{label} must be an HTTPS resource identifier")


def require_sha256(value, label):
    if not isinstance(value, str) or HEX256.fullmatch(value) is None:
        raise Refusal(f"{label} must be a lowercase SHA-256 digest")


def validate_request(words, request):
    command = " ".join(words.upper().split())
    if command not in {COMPOSE, VERIFY}:
        raise Refusal("Command has no shadow binding")
    fields = REQUEST_FIELDS | ({"expected_result_sha256"} if command == VERIFY else set())
    object_with_fields(request, fields, "request")
    if request["composition"] != COMPOSITION or request["components"] != list(CONTRACTS[COMPOSITION][1]):
        raise Refusal("Composition and ordered components must match the published contract")
    if request["proof_scope"] not in ("selected-payloads", "whole-inputs"):
        raise Refusal("Select proof scope selected-payloads or whole-inputs")
    for field in ("max_payload_bytes", "max_witnesses"):
        if type(request[field]) is not int or request[field] < 0:
            raise Refusal(f"{field} must be a nonnegative integer")
    url(request["scope_url"], "Scope")
    url(request["mechanism_url"], "Mechanism")
    inputs = object_with_fields(request["inputs"], INPUT_FIELDS, "input")
    for field in ("before_index", "after_index"):
        item = object_with_fields(inputs[field], {"path", "sha256"}, field)
        require_sha256(item["sha256"], field)
    if command == VERIFY:
        require_sha256(request["expected_result_sha256"], "Expected result")
    return command


def local_input(bundle, value):
    if not isinstance(value, str) or not value or Path(value).anchor:
        raise Refusal("Input paths must be relative to the supplied bundle")
    path = (bundle / value).resolve()
    if not path.is_relative_to(bundle) or not path.is_file():
        raise Refusal("An input is missing or escapes the supplied bundle")
    return path


def check_contracts(catalogue):
    uri = catalogue.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as database:
        database.execute("pragma query_only=on")
        for key, (digest, components) in CONTRACTS.items():
            row = database.execute(
                "select status,contract from record where id=?", (key,)
            ).fetchone()
            if row is None:
                raise Refusal(f"Missing catalogue contract {key}")
            status, raw = row
            contract = json.loads(raw)
            if not isinstance(contract, dict) or not isinstance(status, str):
                raise Refusal(f"Malformed catalogue contract {key}")
            recorded_digest = contract.pop("digest", None)
            if (not status.startswith("demonstrated") or contract.get("status") != status
                    or contract.get("id") != key or contract.get("components") != list(components)
                    or recorded_digest != digest or sha256(canonical(contract)) != digest):
                raise Refusal(f"Catalogue contract identity changed for {key}")
            rows = database.execute(
                "select component from dependency where owner=? order by component", (key,)
            )
            if tuple(item[0] for item in rows) != tuple(sorted(components)):
                raise Refusal(f"Catalogue dependency closure changed for {key}")


def stage_package(seed_root, scratch):
    for relative, expected in PACKAGE.items():
        source = (seed_root / relative).resolve()
        if not source.is_relative_to(seed_root):
            raise Refusal(f"Published source escaped the SEED checkout: {relative}")
        data = source.read_bytes()
        if sha256(data) != expected:
            raise Refusal(f"Published source identity changed for {relative}")
        target = scratch / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def run_composition(request, bundle, seed_root):
    supplied = request["inputs"]
    paths = {
        field: local_input(bundle, supplied[field]) for field in ("before_capture", "after_capture", "database")
    }
    with tempfile.TemporaryDirectory() as directory:
        scratch = Path(directory)
        stage_package(seed_root, scratch)
        for field in ("before_index", "after_index"):
            item = supplied[field]
            data = local_input(bundle, item["path"]).read_bytes()
            if sha256(data) != item["sha256"]:
                raise Refusal(f"Pinned input identity changed for {field}")
            paths[field] = scratch / (field + ".json")
            paths[field].write_bytes(data)
        args = [
            sys.executable, "-I", "-B", str(scratch / "next-compose/state_compare.py"),
            *(str(paths[field]) for field in ("before_capture", "before_index", "after_capture",
                                              "after_index", "database")),
            "--scope=" + request["scope_url"], "--mechanism=" + request["mechanism_url"],
            "--limit", str(request["max_witnesses"]), "--byte-budget", str(request["max_payload_bytes"]),
        ]
        if request["proof_scope"] == "whole-inputs":
            args.append("--verify-inputs")
        result = subprocess.run(args, capture_output=True, encoding="utf-8", timeout=60)
        if result.returncode:
            raise Refusal("Pinned capture comparison refused the inputs")
        return json.loads(result.stdout)


def invoke(words, request, *, catalogue, bundle, seed_root):
    command = validate_request(words, request)
    check_contracts(catalogue)
    replay = run_composition(request, bundle.resolve(), seed_root.resolve())
    receipt = {
        "schema": "seed.capture-composition-receipt.v1",
        "seed_revision": SEED_REVISION,
        "composition": COMPOSITION,
        "source_package_sha256": sha256(canonical(PACKAGE)),
        "contract_sha256": CONTRACTS[COMPOSITION][0],
        "proof_scope": request["proof_scope"],
        "input_indexes_sha256": {key: request["inputs"][key]["sha256"]
                                 for key in ("before_index", "after_index")},
        "limits": {"payload_bytes": request["max_payload_bytes"], "witness_count": request["max_witnesses"]},
        "result": replay,
    }
    result_digest = sha256(canonical(receipt))
    if command == VERIFY and result_digest != request["expected_result_sha256"]:
        raise Refusal("Result digest differs from the replay")
    return {
        "candidate_command": command,
        "admission": "SHADOW_CANDIDATE",
        "status": "verified_replay" if command == VERIFY else "composed",
        "result_sha256": result_digest,
        "receipt": receipt,
    }


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Refusal("Duplicate JSON field")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--catalogue", required=True, type=Path)
    parser.add_argument("--seed-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.input.open("rb") as source:
            raw = source.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise Refusal("Request exceeds the command input budget")
        request = json.loads(raw, object_pairs_hook=unique_fields)
        response = invoke(args.command, request, catalogue=args.catalogue, bundle=args.bundle,
                          seed_root=args.seed_root)
    except (ValueError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        response = {"admission": "SHADOW_CANDIDATE", "status": "refused", "reason": str(error)}
    print(json.dumps(response, indent=2, ensure_ascii=True))
    raise SystemExit(response["status"] == "refused")


if __name__ == "__main__":
    main()
