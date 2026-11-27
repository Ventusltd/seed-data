"""Compare captured resource states, then inspect selected evidence by exact identity."""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_b import composed
from history import git_blob
from magnets import file_sha
from teleprint_index import retrieve

HEX256 = re.compile(r"[0-9a-f]{64}")
HEX160 = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class Capture:
    path: Path
    index: Path
    digest: str
    database_digest: str
    generation: str | None
    captured_at: str | None
    records: dict
    unavailable: set
    index_bytes: int


def open_capture(path, index_path):
    raw = index_path.read_bytes()
    manifest = json.loads(raw)
    if (not HEX256.fullmatch(manifest["input_sha256"])
            or not HEX256.fullmatch(manifest["database_sha256"])):
        raise ValueError("Malformed capture or database digest")
    length = path.stat().st_size
    if type(manifest["bytes"]) is not int or length != manifest["bytes"]:
        raise ValueError("Capture and index lengths differ")
    rows = {}
    for row in manifest["records"]:
        url, start, size = (row[k] for k in ("url", "byte_start", "byte_length"))
        if (not isinstance(url, str) or not url or url in rows or type(start) is not int
                or type(size) is not int or start < 0 or size < 0 or start + size > length
                or not HEX256.fullmatch(row["text_sha256"]) or not HEX160.fullmatch(row["git_blob"])):
            raise ValueError("Ambiguous or malformed indexed resource")
        rows[url] = row
    unavailable = set()
    for item in manifest["not_read"]:
        if (not isinstance(item, list) or len(item) != 2
                or not all(isinstance(value, str) and value for value in item)
                or item[0] in rows or item[0] in unavailable):
            raise ValueError("Ambiguous or malformed unread resource")
        unavailable.add(item[0])
    return Capture(path, index_path, manifest["input_sha256"], manifest["database_sha256"],
                   manifest.get("screen", {}).get("generation"),
                   manifest.get("screen", {}).get("capturedAt"), rows, unavailable, len(raw))


def classify(before, after, scope_prefix):
    urls = set(before.records) | set(after.records) | before.unavailable | after.unavailable
    counts = dict(identical=0, changed=0, before_only=0, after_only=0, unread=0)
    changes = []
    for url in sorted(urls):
        if not url.startswith(scope_prefix):
            continue
        left, right = before.records.get(url), after.records.get(url)
        a = left["text_sha256"] if left else None
        b = right["text_sha256"] if right else None
        if url in before.unavailable or url in after.unavailable:
            status = "unread"
        elif left is None:
            status = "after_only"
        elif right is None:
            status = "before_only"
        else:
            status = "identical" if a == b else "changed"
        counts[status] += 1
        if status != "identical":
            changes.append(dict(url=url, status=status, before_sha256=a, after_sha256=b,
                                before_unread=url in before.unavailable,
                                after_unread=url in after.unavailable))
    return counts, changes


def selected_source(capture, url, database):
    return composed(capture.path, url, database, capture.index)


def from_captures(before, after, database, scope_prefix, mechanism_url, limit, byte_budget,
                  compare_metadata=classify, audit_source=selected_source):
    if not scope_prefix or type(limit) is not int or type(byte_budget) is not int or limit < 0 or byte_budget < 0:
        raise ValueError("Use a nonempty scope and nonnegative integer witness limits")
    if before.database_digest != after.database_digest:
        raise ValueError("Capture indexes disagree on the recorded STARS database identity")
    counts, changes = compare_metadata(before, after, scope_prefix)
    result = dict(scope=scope_prefix, before_sha256=before.digest, after_sha256=after.digest,
                  before_generation=before.generation, after_generation=after.generation,
                  before_captured_at=before.captured_at, after_captured_at=after.captured_at,
                  recorded_database_sha256=before.database_digest, counts=counts, changes=changes,
                  mechanism=None, witnesses=[], deferred_witnesses=0)
    data = dict(index_bytes=before.index_bytes + after.index_bytes,
                payload_bytes=0, sqlite_queries=0)

    def payload(capture, url):
        record = capture.records[url]
        raw = retrieve(capture.path, record)
        if git_blob(raw) != record["git_blob"]:
            raise ValueError("Index Git identity differs from digest-verified payload")
        data["payload_bytes"] += len(raw)
        return raw

    if mechanism_url:
        if mechanism_url not in before.records or mechanism_url not in after.records:
            raise ValueError("Requested mechanism must have an indexed body in both captures")
        results, inspected = [], {}
        for capture in (before, after):
            # The prior SEED verifies the bytes in each capture. Inspect a distinct
            # verified body once more for the scope literal.
            row = capture.records[mechanism_url]
            size, blob = row["byte_length"], row["git_blob"]
            extra = 0 if blob in inspected else size
            if data["payload_bytes"] + size + extra > byte_budget:
                raise ValueError("Payload budget is too small for both mechanism witnesses")
            proven, input_bytes, queries = audit_source(capture, mechanism_url, database)
            if proven["status"] != "byte-identical":
                raise ValueError("Mechanism attribution refused: " + proven["status"])
            data["index_bytes"] += capture.index_bytes
            data["payload_bytes"] += input_bytes - capture.index_bytes
            data["sqlite_queries"] += queries
            if blob not in inspected:
                inspected[blob] = scope_prefix.encode() in payload(capture, mechanism_url)
            results.append(dict(tablet=proven["tablet"], git_blob=proven["git_blob"],
                                occurrences=proven["occurrences"], scope_literal=inspected[blob]))
        result["mechanism"] = dict(url=mechanism_url, before=results[0], after=results[1],
                                   same_source=results[0]["git_blob"] == results[1]["git_blob"])
    for row in changes:
        if row["status"] == "unread":
            continue
        url = row["url"]
        sides = [(side, capture) for side, capture in (("before", before), ("after", after))
                 if url in capture.records]
        size = sum(capture.records[url]["byte_length"] for _, capture in sides)
        if (len(result["witnesses"]) >= limit or data["payload_bytes"] + size > byte_budget):
            result["deferred_witnesses"] += 1
            continue
        sample = {}
        for side, capture in sides:
            payload(capture, url)
            sample[side] = capture.records[url]["text_sha256"]
        result["witnesses"].append(dict(url=url, verified_sha256=sample))
    return result, data


def compare(before_capture: Path, before_index: Path, after_capture: Path, after_index: Path,
            database: Path, scope_prefix: str, mechanism_url: str | None = None,
            limit: int = 2, byte_budget: int = 1_000_000):
    return from_captures(open_capture(before_capture, before_index), open_capture(after_capture, after_index),
                         database, scope_prefix, mechanism_url, limit, byte_budget)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before_capture", "before_index", "after_capture", "after_index", "database"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--mechanism")
    parser.add_argument("--limit", type=int, default=2)
    parser.add_argument("--byte-budget", type=int, default=1_000_000)
    parser.add_argument("--verify-inputs", action="store_true",
                        help="Rehash the complete captures and STARS snapshot once before comparing")
    args = parser.parse_args()
    before = open_capture(args.before_capture, args.before_index)
    after = open_capture(args.after_capture, args.after_index)
    if args.verify_inputs:
        if any(file_sha(item.path) != item.digest for item in (before, after)):
            raise ValueError("Capture identity differs from index")
        if file_sha(args.database) != before.database_digest:
            raise ValueError("SQLite snapshot differs from the recorded source identity")
    proof, usage = from_captures(before, after, args.database, args.scope, args.mechanism,
                                 args.limit, args.byte_budget)
    print(json.dumps(dict(evidence=proof, resources=usage, full_inputs_rehashed=args.verify_inputs), indent=2))


if __name__ == "__main__":
    main()

