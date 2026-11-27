# COMPOSE INSTRUMENTS and VERIFY RESULT

Both commands are shadow candidates. They exercise the reviewed captured-state comparison at the [pinned SEED revision](https://github.com/Ventusltd/seed-data/tree/153c1159ff58edcb8be5f598c2c78d13c85b6afd/experiments/economical-seeds). They await VEDIC admission.

**COMPOSE INSTRUMENTS** accepts the exact published comparison and its ordered inputs `audit-captured-source` and `capture-evidence`. It validates all four dependency records and six source files by digest before running the registered comparison. It returns capture observations, selected body witnesses, exact historical source when requested through the mechanism URL, and a deterministic receipt digest.

**VERIFY RESULT** accepts the same request with an expected receipt digest. It re-executes the pinned comparison against the supplied inputs, then checks that the receipt reproduces exactly. In `selected-payloads` mode it certifies the selected evidence and the pinned metadata contract. In `whole-inputs` mode it also rehashes both captures and the STARS snapshot against the pinned index declarations. Capture association, rendering and runtime causation have separate evidence requirements.

The adapter accepts HTTPS resource identifiers, which it uses as labels without fetching their URLs. Inputs must resolve inside the supplied local bundle. Unknown commands, extra fields, arbitrary composition, incompatible or reordered components, missing or altered dependencies, changed input indexes, corrupted witnesses and inadequately scoped requests refuse. The runtime does no model inference and uses no GPU.

## Run the proof

Set `SEED_EXPERIMENT_ROOT` to the `experiments/economical-seeds` directory of the pinned checkout and run Python 3.11 or later from this directory.

```text
python -B -m unittest -v test_vedic_commands.py
```

All 11 offline tests passed. The synthetic fixture distinguishes identical, changed, before-only, after-only and unread resources. The changed mechanism traces from fixture tablet 7740 to fixture tablet 7741. Those numbers label synthetic records for this proof. The tests also show why an unselected byte mutation leaves a selected-scope claim valid and invalidates whole-input proof. [Measured fixture evidence](receipt.json)

## Invoke with a local bundle

Use the pinned SEED kit to build a catalogue with the captured-state comparison record. Put the two captures, their indexes and their common STARS snapshot inside a bundle. The original large captures are outside this kit.

```text
python seed_discover.py build --record next-compose/instrument.json
python vedic_commands.py "COMPOSE INSTRUMENTS" --input compose.json --bundle bundle --catalogue catalogue.sqlite --seed-root seed-kit
python vedic_commands.py "VERIFY RESULT" --input verify.json --bundle bundle --catalogue catalogue.sqlite --seed-root seed-kit
```

The first line runs from the SEED kit directory. Give `--catalogue` the resulting catalogue path. A compose request has this shape, using the actual lower-case SHA-256 of each index in place of the placeholders.

```json
{
  "composition": "compare-captured-state",
  "components": ["audit-captured-source", "capture-evidence"],
  "inputs": {
    "before_capture": "before.txt",
    "before_index": {"path": "before.json", "sha256": "<64 lowercase hexadecimal digits>"},
    "after_capture": "after.txt",
    "after_index": {"path": "after.json", "sha256": "<64 lowercase hexadecimal digits>"},
    "database": "stars.sqlite"
  },
  "scope_url": "https://example.invalid/history/",
  "mechanism_url": "https://example.invalid/overlay.js",
  "max_payload_bytes": 65536,
  "max_witnesses": 2,
  "proof_scope": "selected-payloads"
}
```

For `verify.json`, add `expected_result_sha256` from the composed result. Request the same proof scope and limits. For a full-input claim, compose and verify with `whole-inputs`. Keep the bundle stable while either command is executing.

The selected-scope fixture comparison reports 6,784 index bytes, 244 selected payload bytes and six SQLite queries. These are the comparison counters. Exact source staging and process startup are additional costs. This proof establishes repeatability and refusal behavior.
