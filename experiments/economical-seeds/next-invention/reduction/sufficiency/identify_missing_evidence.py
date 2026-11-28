"""Bounded evidence sufficiency for a fictional engineering bench question."""

import argparse
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import stat

QUESTION = "synthetic-sealed-bench-v1"
PREDICATES = {
    "peak_force": {"unit": "N", "op": ">=", "threshold": 12},
    "leak_volume": {"unit": "mL", "op": "<=", "threshold": 3},
}
NONOBSERVATIONS = {"missing", "unsearched", "withheld"}
SHA256 = re.compile(r"[0-9a-f]{64}")
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique_keys)


def fields(value, expected):
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("Unexpected input fields")


def time(value):
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        raise ValueError("Use a whole-second UTC timestamp")
    return datetime.fromisoformat(value)


def uint(value):
    return type(value) is int and value >= 0


def valid_digest(value):
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def require_text(*values):
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Blank evidence identity or locator")


def indexed_observations(manifest, request, as_of):
    fields(manifest, {"schema", "subject", "evidence"})
    if manifest["schema"] != "seed.synthetic-bench-evidence.v1" or manifest["subject"] != request["subject"]:
        raise ValueError("Index question or subject mismatch")
    if not isinstance(manifest["evidence"], list):
        raise ValueError("Expected an evidence index")
    by_metric, ignored, identities = defaultdict(list), 0, set()
    for row in manifest["evidence"]:
        if not isinstance(row, dict):
            raise ValueError("Expected an evidence index record")
        base = {"id", "metric", "source", "state"}
        state = row.get("state")
        if state == "observed":
            fields(row, base | {"observed_at", "path", "sha256", "bytes"})
            timestamp = time(row["observed_at"])
            require_text(row["path"])
            if not valid_digest(row["sha256"]) or not uint(row["bytes"]):
                raise ValueError("Invalid observation identity or size")
            if timestamp > as_of:
                state = "future"
            elif (as_of - timestamp).total_seconds() > request["max_age_seconds"]:
                state = "stale"
        elif isinstance(state, str) and state in NONOBSERVATIONS:
            fields(row, base)
        else:
            raise ValueError("Unknown evidence completeness")
        require_text(row["id"], row["metric"], row["source"])
        if row["id"] in identities:
            raise ValueError("Duplicate evidence identity")
        identities.add(row["id"])
        if row["metric"] in PREDICATES:
            by_metric[row["metric"]].append((state, row))
        else:
            ignored += 1
    return by_metric, ignored


class Budget:
    def __init__(self, bundle, maximum):
        self.bundle = bundle.resolve()
        self.maximum = maximum
        self.used = 0
        self.opened = 0

    def inspect(self, row, request, rule):
        size = row["bytes"]
        if self.used + size > self.maximum:
            return "budget_exhausted", None
        name = Path(row["path"])
        try:
            path = (self.bundle / name).resolve()
            if name.anchor or not path.is_relative_to(self.bundle):
                return "invalid_locator", None
            metadata = path.stat()
            if not stat.S_ISREG(metadata.st_mode):
                return "invalid_locator", None
            if metadata.st_size != size:
                return "corrupted", None
            with path.open("rb") as stream:
                self.opened += 1
                raw = stream.read(size)
                self.used += len(raw)
            if len(raw) != size or sha256(raw) != row["sha256"] or path.stat().st_size != size:
                return "corrupted", None
        except FileNotFoundError:
            return "missing", None
        except OSError:
            return "unavailable", None
        except (ValueError, RuntimeError):
            return "invalid_locator", None
        try:
            claim = decode(raw)
            fields(claim, {"subject", "metric", "observed_at", "value", "unit"})
        except (ValueError, UnicodeError):
            return "invalid_payload", None
        if (claim["subject"] != request["subject"] or claim["metric"] != row["metric"]
                or claim["observed_at"] != row["observed_at"] or claim["unit"] != rule["unit"]
                or not uint(claim["value"])):
            return "invalid_payload", None
        return "verified", claim["value"]


def witness(row, state, value=None):
    result = {"id": row["id"], "source": row["source"], "state": state}
    for key in ("observed_at", "sha256"):
        if key in row:
            result[key] = row[key]
    if value is not None:
        result["value"] = value
    return result


def metric_result(metric, rows, budget, request):
    rule = PREDICATES[metric]
    result = {"metric": metric, "predicate": rule, "status": "unknown", "witnesses": [],
              "unresolved": []}
    groups = {}
    for state, row in sorted(rows, key=lambda item: item[1]["id"]):
        if state == "observed":
            key = (row["sha256"], row["bytes"], row["observed_at"])
            groups.setdefault(key, []).append(row)
        else:
            result["witnesses"].append(witness(row, state))
            if state in NONOBSERVATIONS:
                result["unresolved"].append({"state": state, "ids": [row["id"]]})
    if result["unresolved"]:
        result["stop"] = "resolve_indexed_omissions_first"
        result["deferred_ids"] = [row["id"] for group in groups.values() for row in group]
        return result
    if not groups:
        result["unresolved"] = [{"state": "fresh_observation_required",
                                "ids": [entry["id"] for entry in result["witnesses"]]}]
        result["stop"] = "no_current_payload"
        return result

    values = {}
    group_list = list(groups.values())
    for ordinal, group in enumerate(group_list):
        tried = []
        for position, row in enumerate(group):
            state, value = budget.inspect(row, request, rule)
            result["witnesses"].append(witness(row, state, value))
            if state == "verified":
                values[value] = row["id"]
                result["witnesses"].extend(witness(item, "duplicate_unread") for item in group[position + 1:])
                break
            tried.append({"state": state, "ids": [row["id"]]})
        else:
            result["unresolved"].extend(tried)
            result["deferred_ids"] = [row["id"] for rest in group_list[ordinal + 1:] for row in rest]
            result["stop"] = "resolve_required_payloads"
            return result
        if len(values) > 1:
            result["unresolved"].append({"state": "conflicting", "ids": sorted(values.values())})
            result["deferred_ids"] = [row["id"] for rest in group_list[ordinal + 1:] for row in rest]
            result["stop"] = "reconcile_conflicting_values"
            return result
    value, = values
    passes = value >= rule["threshold"] if rule["op"] == ">=" else value <= rule["threshold"]
    result.update(status="supported" if passes else "contradicted", measured_value=value,
                  stop="predicate_answered")
    return result


def assess(request, index_raw, bundle):
    fields(request, {"question", "subject", "as_of", "max_age_seconds", "max_payload_bytes",
                     "manifest_sha256"})
    require_text(request["subject"])
    if request["question"] != QUESTION or not uint(request["max_age_seconds"]) or not uint(request["max_payload_bytes"]):
        raise ValueError("Unsupported question or invalid evidence budget")
    as_of = time(request["as_of"])
    digest = sha256(index_raw)
    if not valid_digest(request["manifest_sha256"]) or digest != request["manifest_sha256"]:
        raise ValueError("Evidence index SHA-256 differs from the declared pin")
    rows, ignored = indexed_observations(decode(index_raw), request, as_of)
    budget = Budget(bundle, request["max_payload_bytes"])
    results = [metric_result(metric, rows[metric], budget, request) for metric in PREDICATES]
    complete = all(row["status"] != "unknown" for row in results)
    return {"schema": "seed.synthetic-evidence-sufficiency.v1", "question": QUESTION,
            "subject": request["subject"], "as_of": request["as_of"], "manifest_sha256": digest,
            "status": "evidence_sufficient" if complete else "additional_evidence_required",
            "predicates": results, "resources": {"index_bytes": len(index_raw),
                                                 "payload_reads": budget.opened,
                                                 "payload_bytes": budget.used,
                                                 "ignored_index_rows": ignored}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = assess(decode(args.request.read_bytes()), args.manifest.read_bytes(), args.bundle)
    except (ValueError, OSError, OverflowError) as error:
        print(json.dumps({"status": "refused", "reason": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
