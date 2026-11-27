# Compare captured application states

This instrument classifies recorded resource observations by URL and digest. Select a scope and a small witness budget. The instrument retrieves and verifies only the selected payloads and can reconstruct an explicitly named mechanism against STARS on either side. Observation-only means a resource was observed in a single capture. The result leaves unobserved application behaviour and causation open. A literal prefix in verified source supports a possible dependency. The probe has no runtime request trace.

## Run

From this directory, with the other economical SEEDS in the parent directory:

```sh
python -m unittest -v test_state_compare.py
python bench_state_compare.py --fixture --repeat 3
python state_compare.py BEFORE.txt BEFORE.json AFTER.txt AFTER.json modular.sqlite --scope 'https://raw.githubusercontent.com/Ventusltd/lightning/main/data/history/' --mechanism 'https://ventusltd.github.io/gridatlas/atlas/modules/202610291043-uk-lightning-overlay.js'
```

The captures and their prevalidated byte indexes are user-supplied. Use `--verify-inputs` when a new copy of either input or the STARS database needs full digest verification. A normal invocation gives equal recorded database IDs and verifies the selected evidence. For an inventory-only run, omit `--mechanism` and set `--limit 0 --byte-budget 0`. The database stays read-only. The portable fixture manufactures its own tiny inputs and includes the normal and changed-mechanism cases. [Instrument contract](instrument.json)

## New result

Both GridAtlas captures report generation **202611222343**. Their metadata shows **36 shared resources with identical indexed digests, 152 earlier-only, and one unread on both sides**. A metadata-only query used 114,230 index bytes, zero selected payload bytes and zero SQLite queries. Two scoped payloads were independently verified. Eleven further witnesses were deferred by the selection limit.

Within the lightning history prefix, thirteen resources were observed only in the earlier capture. The named lightning overlay was independently byte-reconstructed in both runs as **STARS tablet 7740** with **11 recorded placements**. Both source bodies have the same Git identity and contain the scoped resource prefix. The observed difference therefore coexists with unchanged verified overlay code. The synthetic changed-mechanism test resolves two different tablets and leaves the causal claim open. [Measured receipt](measured.json) · [Broader inventory](inventory-summary.json)

## Equal-index comparison

Seven fresh workers per arm returned identical reports on the historical capture pair. The independent comparator uses a SQL set comparison and the previously independent indexed provenance implementation. The arms share the CLI, validated inputs, bounded sampling and evidence schema. Peak RSS includes interpreter startup. Cache state was uncontrolled. CPU timing is quantized.

| Arm | Median operation | Median peak RSS | Logical index and payload |
| --- | ---: | ---: | ---: |
| Composition | 20.10 ms | 30.31 MB | 445,051 bytes |
| Independent indexed | 22.14 ms | 30.11 MB | 445,051 bytes |

Both arms issued six read-only SQLite queries for the mechanism. Full capture digest verification was measured separately once at 77.08 ms and 32,193,123 logical capture bytes. The database digest is an existing pinned prerequisite. The run establishes comparable execution resources at equal indexing, with opposite directions for median wall time and memory. No claim of intrinsically faster composition follows from these trials. [Raw trials](measured.json)

Both implementations came from one agent using shared scaffolding and pre-existing primitives. Recorded UTC authoring milestones indicate elapsed spans. Genuine matched greenfield effort, authoring inference, human work time and energy are unresolved. Both timed arms ran unattended with zero human interventions and zero model calls. The synthetic probes cover incomplete, changed, and corrupted inputs. The initial legacy fixture cleanup failure is recorded alongside the successful tests. [Authoring scope and failure](authoring.json) · [Portable fixture receipt](fixture-receipt.json)

