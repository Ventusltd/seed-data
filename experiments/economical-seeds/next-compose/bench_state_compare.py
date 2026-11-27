"""Run equivalent captured-state comparison arms in interleaved fresh workers."""
import argparse
import json
import statistics
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from state_compare import compare, open_capture
from experiment_b import process_peak
from fixture import MECHANISM, SCOPE, make_fixture
from magnets import file_sha
from state_compare_baseline import compare as direct

MODES = {"composition": compare, "conventional_indexed": direct}


def sample(mode, inputs, scope, mechanism, limit, budget):
    start, cpu = time.perf_counter_ns(), time.process_time_ns()
    evidence, measured = MODES[mode](*inputs, scope, mechanism, limit, budget)
    cpu_ns = time.process_time_ns()-cpu
    elapsed_ns = time.perf_counter_ns()-start
    return evidence, dict(**measured, cpu_ns=cpu_ns, elapsed_ns=elapsed_ns,
                          peak_rss_bytes=process_peak())


def preflight(inputs):
    start, cpu = time.perf_counter_ns(), time.process_time_ns()
    for capture, index_path in zip(inputs[::2][:2], inputs[1::2]):
        witness = open_capture(capture,index_path)
        if file_sha(capture) != witness.digest:
            raise ValueError("Capture preflight digest differs from index")
    return dict(elapsed_ns=time.perf_counter_ns()-start, cpu_ns=time.process_time_ns()-cpu,
                logical_capture_bytes=inputs[0].stat().st_size+inputs[2].stat().st_size)


def run(inputs, scope, mechanism, limit, budget, repeat):
    check = preflight(inputs)
    rounds = {key:[] for key in MODES}
    args = [*map(str,inputs),"--scope",scope,"--limit",str(limit),"--byte-budget",str(budget)]
    if mechanism:
        args += ["--mechanism",mechanism]
    expected = None
    for i in range(repeat):
        schedule = list(MODES) if i % 2 == 0 else list(reversed(MODES))
        for mode in schedule:
            start = time.perf_counter_ns()
            command = [sys.executable, str(Path(__file__).resolve()), *args, "--worker", mode]
            response = subprocess.run(command, check=True, text=True, capture_output=True, encoding="utf-8")
            fresh_ns = time.perf_counter_ns()-start
            evidence, usage = json.loads(response.stdout)
            if expected is None:
                expected = evidence
            elif expected != evidence:
                raise ValueError("Arms produced different evidence")
            rounds[mode].append(dict(**usage, fresh_process_ns=fresh_ns))
    medians = {mode:{key:statistics.median(sample[key] for sample in samples)
                     if samples[0][key] is not None else None for key in samples[0]}
               for mode,samples in rounds.items()}
    return dict(evidence=expected, preflight=check, medians=medians, rounds=rounds,
                interpretation=dict(cache="Filesystem cache uncontrolled",
                    physical_io="Unmeasured. Byte counters count logical index and selected payload reads.",
                    peak_rss="Fresh interpreter peak resident working set includes startup",
                    energy="Unmeasured because no validated meter was available",
                    gpu="Unused", execution_inference_calls=0, execution_human_interventions=0,
                    database_identity="Recorded identity from both indexes. STARS file digest verification is a prior prerequisite.",
                    authoring="Both arms use the same disclosure and evidence orchestration. Compared the state classifier and attribution implementation.",
                    timing="Timer granularity can report zero CPU time for short Windows operations."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="*")
    parser.add_argument("--scope")
    parser.add_argument("--mechanism")
    parser.add_argument("--limit", default=2, type=int)
    parser.add_argument("--byte-budget", default=1_000_000, type=int)
    parser.add_argument("--repeat", default=7, type=int)
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--worker", choices=MODES, help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with ExitStack() as stack:
        if args.fixture and not args.inputs:
            folder = stack.enter_context(TemporaryDirectory())
            inputs = make_fixture(Path(folder))
            scope, mechanism = SCOPE, MECHANISM
        elif len(args.inputs) == 5 and args.scope and not args.fixture:
            inputs, scope, mechanism = args.inputs, args.scope, args.mechanism
        else:
            parser.error("provide --fixture or both captures, both indexes, a STARS database and --scope")
        if args.repeat < 1:
            parser.error("repeat must be positive")
        result = (sample(args.worker, inputs, scope, mechanism, args.limit, args.byte_budget)
                  if args.worker else run(inputs, scope, mechanism, args.limit, args.byte_budget, args.repeat))
    serialized = json.dumps(result, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            file.write(serialized+"\n")
    else:
        print(serialized)


if __name__ == "__main__":
    main()

