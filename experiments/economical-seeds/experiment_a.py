"""Benchmark Experiment A on an existing GridAtlas teleprint and read-only STARS."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from magnets import DB, read_json
from teleprint_index import index, retrieve


ROOT = Path(__file__).resolve().parent
ORACLE = ROOT / "evidence" / "teleprint" / "larger-index.json"
SECTION = re.compile(rb"={78}\nFILE: ([^\r\n]+)\n([0-9]+) chars \xc2\xb7 [^\r\n]+\n={78}\n")
END = re.compile(rb"={78}\nEND OF TELEPRINT\n={78}(?:\n|$)")


def process_counters():
    """Current Windows process counters from documented PSAPI and Win32 calls."""
    if sys.platform != "win32":
        return {"peak_working_set_bytes": None, "read_transfer_bytes": None, "cycles": None}
    from ctypes import wintypes

    class Memory(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ("peak_working_set", "working_set",
                "quota_peak_paged", "quota_paged", "quota_peak_nonpaged", "quota_nonpaged",
                "pagefile", "peak_pagefile")
        ]

    class IO(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong)
            for name in ("read_count", "write_count", "other_count", "read_bytes",
                         "write_bytes", "other_bytes")]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    current = kernel.GetCurrentProcess
    current.restype = wintypes.HANDLE
    process = current()
    memory = Memory()
    memory.cb = ctypes.sizeof(Memory)
    get_memory = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    get_memory.argtypes = (wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD)
    get_memory.restype = wintypes.BOOL
    io = IO()
    get_io = kernel.GetProcessIoCounters
    get_io.argtypes = (wintypes.HANDLE, ctypes.POINTER(IO))
    get_io.restype = wintypes.BOOL
    total_cycles = ctypes.c_ulonglong()
    get_cycles = kernel.QueryProcessCycleTime
    get_cycles.argtypes = (wintypes.HANDLE, ctypes.POINTER(ctypes.c_ulonglong))
    get_cycles.restype = wintypes.BOOL
    return {
        "cycles": total_cycles.value if get_cycles(process, ctypes.byref(total_cycles)) else None,
        "peak_working_set_bytes": memory.peak_working_set if get_memory(process, ctypes.byref(memory), memory.cb) else None,
        "read_transfer_bytes": io.read_bytes if get_io(process, ctypes.byref(io)) else None,
    }


def enumerate_headers(raw, url):
    """Scan every header without offsets and split only the requested section."""
    encoded_url = url.encode("utf-8")
    matches = list(SECTION.finditer(raw))
    end = END.search(raw, matches[-1].end()) if matches else None
    if end is None:
        raise ValueError("No complete teleprint")
    selected = [i for i, match in enumerate(matches) if match[1] == encoded_url]
    if len(selected) != 1:
        raise ValueError(f"Expected one section, found {len(selected)}")
    i = selected[0]
    start = matches[i].end()
    stop = (matches[i+1].start() if i+1 < len(matches) else end.start()) - 2
    if raw[stop:stop+2] != b"\n\n":
        raise ValueError("Unexpected section separator")
    return start, raw[start:stop]


def full_find(raw, url):
    """Use the exact URL in a whole-file native search, without an offset index."""
    marker = b"=" * 78 + b"\nFILE: "
    needle = marker + url.encode("utf-8") + b"\n"
    found = raw.find(needle)
    if found < 0 or raw.find(needle, found + len(needle)) >= 0:
        raise ValueError("Expected one exact section header")
    header = SECTION.match(raw, found)
    if not header:
        raise ValueError("Invalid section header")
    start = header.end()
    following = raw.find(marker, start)
    end = END.search(raw, start) if following < 0 else None
    if following < 0 and end is None:
        raise ValueError("No complete teleprint")
    stop = (following if following >= 0 else end.start()) - 2
    if raw[stop:stop+2] != b"\n\n":
        raise ValueError("Unexpected section separator")
    return start, raw[start:stop]


def section_record(index_value, suffix):
    selected = [row for row in index_value["records"] if row["url"].endswith(suffix)]
    if len(selected) != 1:
        raise ValueError(f"Expected one section, found {len(selected)}")
    return selected[0]


def checked_identity(payload, record):
    digest = hashlib.sha256(payload).hexdigest()
    if len(payload) != record["byte_length"] or digest != record["text_sha256"]:
        raise ValueError("Selected section content differs from the expected digest or size")
    return {key: record[key] for key in ("section", "url", "byte_length", "text_sha256", "git_blob", "tablet")}


def run_worker(mode, capture, oracle, suffix):
    counters = process_counters()
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    if mode == "production_index":
        generated = index(capture, DB)
        result = dict(input_sha256=generated["input_sha256"], database_sha256=generated["database_sha256"],
                      section_count=len(generated["records"]), selected=section_record(generated, suffix))
        serial = json.dumps(generated, indent=2).encode("utf-8")
        data_bytes = {"capture": capture.stat().st_size, "stars_database_hash_pass": DB.stat().st_size}
        index_bytes = len(serial)
    else:
        pinned = read_json(oracle)
        record = section_record(pinned, suffix)
        if capture.stat().st_size != pinned["bytes"]:
            raise ValueError("Capture size differs from pinned receipt")
        if mode == "indexed":
            payload = retrieve(capture, record)
            # retrieve already verifies SHA-256. Avoid hashing the selected body twice.
            identity = {key: record[key] for key in ("section", "url", "byte_length", "text_sha256", "git_blob", "tablet")}
            data_bytes = {"capture": len(payload), "provenance_receipt": oracle.stat().st_size}
        else:
            raw = capture.read_bytes()
            find = enumerate_headers if mode == "full_regex" else full_find
            offset, payload = find(raw, record["url"])
            identity = checked_identity(payload, record)
            data_bytes = {"capture": len(raw), "provenance_receipt": oracle.stat().st_size}
        result = dict(capture_sha256=pinned["input_sha256"], database_sha256=pinned["database_sha256"], selected=identity)
        if mode == "focused_setup":
            actual_sha = hashlib.sha256(raw).hexdigest()
            if actual_sha != pinned["input_sha256"]:
                raise ValueError("Whole capture content differs from pinned receipt")
            selected = dict(record, byte_start=offset)
            if offset != record["byte_start"]:
                raise ValueError("Computed offset differs from pinned receipt")
            result["derived_index"] = selected
            # The focused benchmark audits one existing offset. Invocations use the full
            # receipt in both branches, keeping receipt bytes and provenance symmetric.
        index_bytes = None
    elapsed_ms = (time.perf_counter_ns() - start) / 1e6
    cpu_ms = (time.process_time_ns() - cpu) / 1e6
    after = process_counters()
    read_start, read_end = counters["read_transfer_bytes"], after["read_transfer_bytes"]
    cycle_start, cycle_end = counters["cycles"], after["cycles"]
    return dict(elapsed_ms=elapsed_ms, cpu_ms=cpu_ms,
                process_cycles=cycle_end-cycle_start if cycle_start is not None and cycle_end is not None else None, peak_working_set_bytes=after["peak_working_set_bytes"],
                process_read_transfer_bytes=read_end-read_start if read_start is not None and read_end is not None else None,
                logical_input_bytes=sum(data_bytes.values()), input_bytes_by_role=data_bytes,
                serialised_index_bytes=index_bytes, result=result)


def sample(mode, capture, oracle, suffix):
    start = time.perf_counter_ns()
    process = subprocess.run([sys.executable, __file__, "--worker", mode, "--capture", str(capture),
                              "--oracle", str(oracle), "--suffix", suffix],
                             check=True, capture_output=True, encoding="utf-8")
    shell_ms = (time.perf_counter_ns() - start) / 1e6
    return dict(json.loads(process.stdout), fresh_process_including_startup_ms=shell_ms)


def controls(capture, pin, suffix, output):
    record = section_record(pin, suffix)
    original = capture.read_bytes()
    assert retrieve(capture, record) == full_find(original, record["url"])[1]
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="a-tamper-") as temp:
        altered = Path(temp, "copy.txt")
        damaged = bytearray(original)
        damaged[record["byte_start"]] ^= 1
        altered.write_bytes(damaged)
        rejects = {}
        for name, action in (
            ("indexed", lambda: retrieve(altered, record)),
            ("full_integrity", lambda: checked_identity(full_find(altered.read_bytes(), record["url"])[1], record)),
            ("bad_offset", lambda: retrieve(capture, dict(record, byte_start=record["byte_start"]+1))),
            ("missing_resource", lambda: full_find(original, record["url"]+"__missing")),
        ):
            try:
                action()
            except ValueError as exc:
                rejects[name] = str(exc)
            else:
                raise AssertionError(f"Negative control unexpectedly accepted: {name}")
        untouched_target = bytearray(original)
        untouched_target[0] ^= 1
        altered.write_bytes(untouched_target)
        still_matches = bool(retrieve(altered, record))
        whole_changed = hashlib.sha256(untouched_target).hexdigest() != pin["input_sha256"]
        if not (still_matches and whole_changed):
            raise AssertionError("Unexpected out-of-section tamper result")
    return {"rejected": rejects, "out_of_section_tamper": {
        "selective_section_check_accepted": still_matches, "whole_capture_identity_changed": whole_changed
    }}


def medians(samples):
    def stat(key):
        values = [s[key] for s in samples if s[key] is not None]
        return dict(median=statistics.median(values), minimum=min(values), maximum=max(values)) if values else None
    return {key: stat(key) for key in (
        "elapsed_ms", "cpu_ms", "peak_working_set_bytes", "logical_input_bytes",
        "process_read_transfer_bytes", "process_cycles", "fresh_process_including_startup_ms"
    )}


def break_even(cost, baseline, indexed):
    remaining = baseline - indexed
    return math.floor(cost / remaining) + 1 if remaining > 0 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", type=Path, default=ORACLE)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--suffix", default="/railways.geojson")
    parser.add_argument("--rounds", type=int, default=11)
    parser.add_argument("--setup-rounds", type=int, default=3)
    parser.add_argument("--output", type=Path, default=ROOT/"economy"/"a-results.json")
    parser.add_argument("--worker", choices=("full", "indexed", "full_regex", "focused_setup", "production_index"))
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(run_worker(args.worker, args.capture, args.oracle, args.suffix)))
        return
    if args.rounds < 1 or args.setup_rounds < 1:
        parser.error("Round counts must be positive")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    pinned = read_json(args.oracle)
    capture = args.capture or Path(pinned["input"])
    samples = {mode: [] for mode in ("full", "indexed", "full_regex", "focused_setup", "production_index")}
    for i in range(args.rounds):
        modes = ("full", "indexed") if i % 2 == 0 else ("indexed", "full")
        for mode in modes:
            samples[mode].append(sample(mode, capture, args.oracle, args.suffix))
    for _ in range(args.setup_rounds):
        samples["full_regex"].append(sample("full_regex", capture, args.oracle, args.suffix))
    for i in range(args.setup_rounds):
        modes = ("production_index", "focused_setup") if i % 2 == 0 else ("focused_setup", "production_index")
        for mode in modes:
            samples[mode].append(sample(mode, capture, args.oracle, args.suffix))
    selected = samples["full"][0]["result"]
    for mode in ("full", "indexed", "full_regex"):
        if any(s["result"] != selected for s in samples[mode]):
            raise AssertionError("Invocation result or selected provenance differs")
    for s in samples["production_index"]:
        if (s["result"]["input_sha256"], s["result"]["database_sha256"], s["result"]["selected"]) != (
            pinned["input_sha256"], pinned["database_sha256"], section_record(pinned, args.suffix)
        ):
            raise AssertionError("Full index reconstruction disagrees with pinned provenance")
    stats = {mode: medians(values) for mode, values in samples.items()}
    crossover = {
        mode: {key: break_even(stats[mode][key]["median"], stats["full"][key]["median"],
                               stats["indexed"][key]["median"])
               for key in ("elapsed_ms", "cpu_ms", "logical_input_bytes", "fresh_process_including_startup_ms")}
        for mode in ("focused_setup", "production_index")
    }
    receipt = dict(schema="seed.economy.selective-retrieval.v1", verified_result=selected,
                   Python=sys.version, input_capture_bytes=pinned["bytes"],
                   scope="Pinned section identity. Unrelated capture changes are outside per-query verification.",
                   measurement_notes=[
                    "Interleaved fresh Python processes. Filesystem cache was not flushed.",
                    "Elapsed and CPU times bracket the operation. End-to-end fresh-process time includes launch; "
                    "peak working set includes interpreter startup.",
                    "Logical input bytes count application data and receipt reads, not physical storage or network IO.",
                    "Both full paths read the whole capture. The primary full path uses a native exact byte-marker search."
                    " The all-header regex path demonstrates baseline sensitivity. Each verifies only the requested payload.",
                    "Windows process CPU time can quantise short samples to 0 ms. Process cycles include measurement overhead,"
                    " vary with CPU frequency and cannot be interpreted as an energy measurement.",
                    "The focused setup verifies the pinned whole capture and independently checks the requested byte offset. "
                    "It measures single-target first-use verification rather than production index construction.",
                    "The production setup reconstructs and serialises the complete existing index in memory. It hashes the "
                    "STARS database once. It excludes persistent index writes and the CLI preflight database hash.",
                    "Break-even is modelled from measured medians, excludes ongoing maintenance and uses one setup per stable capture.",
                   ], unavailable={"joules":"No validated meter or package-energy counter used",
                                    "gpu":"CPU-only implementation", "human_work_minutes":"No controlled timed participant study",
                                    "ai_development_tokens":"Per-experiment inference telemetry unavailable"},
                   calls_per_invocation={"human_query":1,"ai_inference":0,"network":0},
                   controls=controls(capture, pinned, args.suffix, args.output),
                   medians=stats, break_even_invocations=crossover, samples=samples)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
    print(json.dumps({"medians":stats, "break_even_invocations":crossover, "controls":receipt["controls"]}, indent=2))


if __name__ == "__main__":
    main()
