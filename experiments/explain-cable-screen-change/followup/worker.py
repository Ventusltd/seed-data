"""Verify a bounded evidence packet; share work only for the same digest and version."""
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import sys
import tempfile

PIN = "4e1460f1064550367492463e907ce4e0d7e9b6af630783ebfcb3426e3e551a2b"
QUESTION = "explain-cable-declared-length-v1"
WHEN = "2026-11-28T00:00:00Z"
METRICS = ("before_length", "after_length")
CAP = 512


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(data):
    print(json.dumps(data, separators=(",", ":")), flush=True)


class Adapter:
    def __init__(self, source, reuse):
        if sha(source) != PIN:
            raise ValueError("Evidence implementation differs from its pin")
        module = {}
        exec(compile(source, "pinned-lei04", "exec"), module)
        module["QUESTION"] = QUESTION
        module["PREDICATES"] = {m: {"unit": "flag", "op": ">=", "threshold": 1} for m in METRICS}
        self.assess = module["assess"]
        self.decode = module["decode"]
        self.reuse = reuse
        self.cache = OrderedDict()

    def reply(self, packet):
        if (not isinstance(packet, dict) or set(packet) != {"version", "manifest", "digest", "payloads"}
                or packet["version"] not in ("v1", "v2") or not isinstance(packet["manifest"], str)
                or not isinstance(packet["digest"], str) or not isinstance(packet["payloads"], dict)):
            raise ValueError("Invalid packet or unsupported version")
        manifest = packet["manifest"].encode()
        if sha(manifest) != packet["digest"]:
            raise ValueError("Changed manifest")
        data = self.decode(manifest)
        if not isinstance(data, dict) or data.get("subject") != "fictional-cable":
            raise ValueError("Invalid manifest subject")
        rows = data.get("evidence")
        if not isinstance(rows, list) or len(rows) != len(METRICS):
            raise ValueError("Expected two indexed facts")
        bodies = {}
        for metric, row in zip(METRICS, rows):
            if not isinstance(row, dict) or row.get("metric") != metric:
                raise ValueError("Unexpected metric")
            state = row.get("state")
            if state == "missing":
                continue
            path = metric + ".json"
            if state != "observed" or row.get("path") != path:
                raise ValueError("Unexpected evidence locator or state")
            supplied = packet["payloads"].get(path)
            if not isinstance(supplied, str):
                raise ValueError("Missing indexed evidence")
            raw = supplied.encode()
            if len(raw) != row.get("bytes") or sha(raw) != row.get("sha256"):
                raise ValueError("Changed evidence payload")
            bodies[path] = raw
        count = sum(map(len, bodies.values()))
        if set(bodies) != set(packet["payloads"]) or count > CAP:
            raise ValueError("Unexpected evidence or exhausted byte budget")
        # Manifest binds the body hashes. Each body is hashed before the lookup.
        # Code pin, policy, subject, as-of time and budget are fixed for this worker.
        key = (packet["version"], packet["digest"])
        work = dict(manifest_bytes=len(manifest), payload_bytes_hashed=count)
        if self.reuse and key in self.cache:
            self.cache.move_to_end(key)
            return dict(status="ok", coverage=self.cache[key], cache_hit=True,
                        full_verifications=0, prototype_payload_bytes=0, **work)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for name, raw in bodies.items():
                (path / name).write_bytes(raw)
            req = dict(question=QUESTION, subject="fictional-cable", as_of=WHEN, max_age_seconds=0,
                       max_payload_bytes=CAP, manifest_sha256=packet["digest"])
            verified = self.assess(req, manifest, path)
        coverage = {p["metric"]: p["status"] == "supported" for p in verified["predicates"]}
        if self.reuse:
            self.cache[key] = coverage
            if len(self.cache) > 16:
                self.cache.popitem(last=False)
        return dict(status="ok", coverage=coverage, cache_hit=False, full_verifications=1,
                    prototype_payload_bytes=verified["resources"]["payload_bytes"], **work)


def main():
    source, mode = sys.argv[1:]
    if mode not in ("verify", "reuse"):
        raise ValueError("Invalid adapter mode")
    engine = Adapter(Path(source).read_bytes(), mode == "reuse")
    emit({"status": "ready", "mode": mode})
    for line in sys.stdin:
        try:
            emit(engine.reply(engine.decode(line)))
        except (ValueError, OSError) as error:
            emit({"status": "refused", "reason": str(error)})


if __name__ == "__main__":
    main()

