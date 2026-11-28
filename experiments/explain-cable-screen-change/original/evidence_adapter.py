"""Reuse LEI-04 for fixture length-presence facts, without changing its source."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

PIN = "4e1460f1064550367492463e907ce4e0d7e9b6af630783ebfcb3426e3e551a2b"
QUESTION = "explain-cable-declared-length-v1"
WHEN = "2026-11-28T00:00:00Z"


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


source = Path(sys.argv[1]).read_bytes()
if sha(source) != PIN:
    raise SystemExit("Evidence implementation differs from its pin")
module = {}
exec(compile(source, "pinned-lei04", "exec"), module)
present = json.loads(sys.stdin.buffer.read())
metrics = ("before_length", "after_length")
if set(present) != set(metrics) or any(type(v) is not bool for v in present.values()):
    raise SystemExit("Expected two declared presence flags")
module["QUESTION"] = QUESTION
module["PREDICATES"] = {metric: {"unit": "flag", "op": ">=", "threshold": 1} for metric in metrics}
subject = "fictional-cable"
with tempfile.TemporaryDirectory() as scratch:
    path = Path(scratch)
    rows = []
    for metric in metrics:
        row = {"id": metric, "metric": metric, "source": "validated_case_input", "state": "missing"}
        if present[metric]:
            payload = encode({"subject": subject, "metric": metric, "observed_at": WHEN,
                              "value": 1, "unit": "flag"})
            filename = metric + ".json"
            (path / filename).write_bytes(payload)
            row.update(state="observed", observed_at=WHEN, path=filename, sha256=sha(payload),
                       bytes=len(payload))
        rows.append(row)
    manifest = encode({"schema": "seed.synthetic-bench-evidence.v1", "subject": subject, "evidence": rows})
    request = dict(question=QUESTION, subject=subject, as_of=WHEN, max_age_seconds=0,
                   max_payload_bytes=512, manifest_sha256=sha(manifest))
    result = module["assess"](request, manifest, path)
print(json.dumps({p["metric"]: p["status"] == "supported" for p in result["predicates"]}))

