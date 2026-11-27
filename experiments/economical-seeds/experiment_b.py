"""Compose selective capture retrieval with verified historical byte reconstruction."""
import argparse
import ctypes
import ctypes.wintypes as windows
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from economy.b_baseline import source_audit as standalone
from history import git_blob
from magnets import DB, connect, file_sha, line_ids
from teleprint_index import retrieve

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "evidence/teleprint/larger-index.json"
SELECTED = "202609241251-streaming-parquet-bridge-v9-5.js"
PRINTER = "202609062358-substation-intelligence-v9-63.js"


def choose(catalog, suffix):
    candidates = [item["url"] for item in catalog["records"] if item["url"].endswith(suffix)]
    if len(candidates) != 1:
        raise ValueError(f"Expected one URL for {suffix!r}, got {len(candidates)}")
    return candidates[0]


def restore_bytes(db, packed, sql_count):
    """Reconstruct only the selected tablet using the STARS line-ID convention."""
    order = line_ids(packed)
    ids = sorted(set(order))
    lookup = {}
    for start in range(0, len(ids), 900):
        part = ids[start:start + 900]
        placeholders = ",".join("?" for _ in part)
        lookup.update(db.execute(f"select n,text from line where n in ({placeholders})", part))
        sql_count += 1
    return b"".join(lookup[i] for i in order), sql_count


def composed(capture, url, database, index_path):
    raw_index = index_path.read_bytes()
    catalog = json.loads(raw_index)
    hits = [row for row in catalog["records"] if row["url"] == url]
    if len(hits) != 1:
        return {"status": "ambiguous" if hits else "absent", "url": url}, len(raw_index), 0
    (record,) = hits
    try:
        payload = retrieve(capture, record)
    except ValueError:
        return {"status": "capture-drift", "url": url}, len(raw_index) + record["byte_length"], 0
    digest = hashlib.sha256(payload).hexdigest()
    identity = git_blob(payload)
    data_bytes = len(raw_index) + len(payload)
    if record["git_blob"] != identity:
        return {"status": "index-identity-drift", "url": url}, data_bytes, 0
    out = dict(status="unmatched", url=url, sha256=digest, git_blob=identity, tablet=None,
               occurrences=[])
    with closing(connect(database)) as db:
        item = db.execute("select n,lines from tablet where git_blob=?", (identity,)).fetchone()
        if not item:
            return out, data_bytes, 1
        tablet, packed = item
        restored, sql_count = restore_bytes(db, packed, 1)
        if restored != payload or git_blob(restored) != identity:
            raise ValueError("Historical tablet integrity mismatch")
        occurrences = db.execute("""
            select o.repo,o.commit_sha,o.path,c.date from occurrence o
            left join commit_info c on o.repo=c.repo and o.commit_sha=c.sha
            where o.tablet=? order by o.repo,o.commit_sha,o.path
        """, (tablet,)).fetchall()
        out.update(status="byte-identical", tablet=tablet, occurrences=occurrences)
        return out, data_bytes, sql_count + 1


def process_peak():
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", windows.DWORD), ("PageFaultCount", windows.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                             "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                             "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")
            ]
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = windows.HANDLE
        psapi = ctypes.windll.psapi
        psapi.GetProcessMemoryInfo.argtypes = (
            windows.HANDLE, ctypes.POINTER(Counters), windows.DWORD)
        values = Counters()
        values.cb = ctypes.sizeof(values)
        if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(values), values.cb):
            return values.PeakWorkingSetSize
    elif sys.platform.startswith(("linux", "darwin")):
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak * (1024 if sys.platform.startswith("linux") else 1)
    return None


MODES = {
    "composition": composed,
    "standalone-indexed": standalone,
    "standalone-whole-capture": lambda capture, url, database, _: standalone(capture, url, database),
}


def sample(mode, capture, url, database, index_path):
    start, cpu_start = time.perf_counter_ns(), time.process_time_ns()
    result, count, queries = MODES[mode](capture, url, database, index_path)
    return dict(result=result, logical_capture_and_index_bytes=count, sqlite_selects=queries,
                elapsed_ns=time.perf_counter_ns() - start, cpu_ns=time.process_time_ns() - cpu_start,
                peak_worker_rss_bytes=process_peak())


def digest_check(path, expected):
    start, cpu_start = time.perf_counter_ns(), time.process_time_ns()
    actual = file_sha(path)
    if actual != expected:
        raise ValueError(f"Input digest drift for {path.name}")
    return dict(sha256=actual, logical_bytes=path.stat().st_size,
                elapsed_ns=time.perf_counter_ns() - start, cpu_ns=time.process_time_ns() - cpu_start)


def negative_cases(capture, database, index_path, selected, catalog):
    controls = []
    absent = selected + ".missing"
    missing_loose = choose(catalog, "/railways.geojson")
    for label, url, expected in (("missing URL", absent, "absent"),
                                 ("captured payload has no STARS tablet", missing_loose, "unmatched")):
        results = {mode: fn(capture, url, database, index_path)[0] for mode, fn in MODES.items()}
        assert all(outcome == results["composition"] for outcome in results.values())
        assert results["composition"]["status"] == expected
        controls.append(dict(label=label, expected=expected, statuses={k: v["status"] for k, v in results.items()}))

    (target,) = [record for record in catalog["records"] if record["url"] == selected]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        duplicate = folder / "duplicate-index.json"
        duplicate.write_text(json.dumps(dict(catalog, records=[*catalog["records"], target])), encoding="utf-8")
        wrong_id = folder / "wrong-identity.json"
        wrong_id.write_text(json.dumps(dict(catalog, records=[
            dict(record, git_blob="0" * 40) if record["url"] == selected else record
            for record in catalog["records"]
        ])), encoding="utf-8")
        corrupt = folder / "changed-payload.txt"
        changed = bytearray(capture.read_bytes())
        changed[target["byte_start"]] ^= 1
        corrupt.write_bytes(changed)
        indexed = {mode: fn for mode, fn in MODES.items() if mode != "standalone-whole-capture"}
        for label, path, manifest, expected in (
                ("ambiguous indexed URL", capture, duplicate, "ambiguous"),
                ("selected content differs from pinned index", corrupt, index_path, "capture-drift"),
                ("index Git identity differs from digest-verified payload", capture, wrong_id, "index-identity-drift")):
            results = {mode: fn(path, selected, database, manifest)[0]["status"] for mode, fn in indexed.items()}
            assert set(results.values()) == {expected}
            controls.append(dict(label=label, expected=expected, statuses=results))
    return controls


def benchmark(capture, database, index_path, repetitions):
    initial = time.perf_counter_ns()
    catalog = json.loads(index_path.read_bytes())
    integrity = dict(capture=digest_check(capture, catalog["input_sha256"]),
                     database=digest_check(database, catalog["database_sha256"]),
                     reusable_index=file_sha(index_path))
    if repetitions < 1:
        raise ValueError("At least one measured repetition is required")
    runs = {mode: [] for mode in MODES}
    witnesses = {}
    controls = negative_cases(capture, database, index_path, choose(catalog, SELECTED), catalog)
    for step in range(repetitions):
        modes = list(MODES)
        modes = modes[step % len(modes):] + modes[:step % len(modes)]
        suffix = (SELECTED, PRINTER)[step % 2]
        url = choose(catalog, suffix)
        for mode in modes:
            proc = subprocess.run([sys.executable, __file__, "--sample", mode,
                                   "--capture", str(capture), "--database", str(database),
                                   "--index", str(index_path), "--resource", url],
                                  check=True, capture_output=True, text=True)
            reading = json.loads(proc.stdout)
            witness = reading.pop("result")
            expected_tablet = {SELECTED: 6504, PRINTER: 1648}[suffix]
            assert witness["status"] == "byte-identical" and witness["tablet"] == expected_tablet
            if suffix in witnesses:
                assert witnesses[suffix] == witness
            else:
                witnesses[suffix] = witness
            runs[mode].append(dict(resource=suffix, **reading))
    summary = {
        mode: {
            suffix: {k: statistics.median(row[k] for row in rows
                                           if row["resource"] == suffix and row[k] is not None)
                     for k in rows[0] if k != "resource" and rows[0][k] is not None}
            for suffix in witnesses
        }
        for mode, rows in runs.items()
    }
    return dict(
        platform=platform.platform(), python=sys.version, repetitions_per_mode=repetitions,
        elapsed_benchmark_ns=time.perf_counter_ns() - initial,
        prerequisite_integrity=integrity, witnesses=witnesses, controls=controls,
        raw_samples=runs, medians_by_resource=summary, inputs=dict(
            capture=capture.name, index=index_path.name, database=database.name),
        code=dict(composition_entry_sha256=file_sha(Path(__file__)),
                  independent_baseline_sha256=file_sha(ROOT / "economy/b_baseline.py"),
                  capture_retrieval_seed_sha256=file_sha(ROOT / "teleprint_index.py"),
                  historical_identity_seed_sha256=file_sha(ROOT / "history.py")),
        scope=dict(
            measured="Fresh workers, filesystem cache uncontrolled, function wall/CPU excludes process bootstrap; worker peak RSS includes Python base.",
            bytes="Logical payload/index bytes read or whole mapped input length searched, excludes SQLite page reads and physical disk I/O.",
            equivalent="Both indexed implementations pin the retrieved section digest. Whole-capture mode scans framing and verifies the selected bytes against STARS; a separate common prerequisite checks the full capture and database hashes once.",
            ai="0 calls/tokens during invocations. Historical and authoring AI token totals, human decision counts, and development effort unavailable.",
            energy="Unavailable. GPU unused.",
            exclusions="Index creation accounted in Experiment A. No claims about selected source being the originally served network response, about runtime behaviour, or about deployment."),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path)
    p.add_argument("--database", default=DB, type=Path)
    p.add_argument("--index", default=INDEX, type=Path)
    p.add_argument("--resource", help="Exact captured URL for a single audited invocation")
    p.add_argument("--sample", choices=MODES, help=argparse.SUPPRESS)
    p.add_argument("--repetitions", default=12, type=int)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.sample:
        print(json.dumps(sample(args.sample, args.capture, args.resource, args.database, args.index)))
        return
    capture = args.capture
    if capture is None:
        capture = Path(json.loads(args.index.read_bytes())["input"])
    if args.resource:
        result = composed(capture, args.resource, args.database, args.index)[0]
    else:
        result = benchmark(capture, args.database, args.index, args.repetitions)
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
