# Economical SEEDS

This kit preserves the 28 evidence-linked instrument records, prior benchmark receipts, a bounded discovery index and the verified source-provenance composition. The recorded original inputs stay externally addressable through their hashes. The kit uses its own SQLite catalogue and opens Modular Star read-only when an executable requires it.

## Discover before opening source

Use Python 3.11 or later with SQLite FTS5. Run these commands from this directory.

```text
python seed_discover.py build --record next-rail/rail-record.json --record next-compose/instrument.json
python seed_discover.py find "verify a captured component against exact historical source" --top 1 --expand-depth 1 --demonstrated
python seed_plan.py "locate an ordinal in a large hierarchy" --provide ordinal=17901 --provide cartridge=universe.json
```

The catalogue starts with [28 committed contracts](economy/catalogue.json). The two explicit records above register the new bounded achievements without rewriting the preserved catalogue. Choose a different destination with the global `--catalogue` option. `find` queries only the local catalogue. `seed_plan.py` uses narrow declared contracts to identify a bounded invocation, list missing inputs or mark an objective for investigation. A ready plan supplies an argument vector. The invocation then checks the actual input and output. An objective with merely lexical similarity remains open. New validated instruments can be added with `seed_discover.py register record.json` and a matching route can be added to the reviewed [route list](economy/routes.json).

## Reproduce the prior receipts

The measured selective retrieval reduced median operation time from **12.12 to 2.50 ms**, peak working set from **45.25 to 26.67 MB** and logical input by **96.8%**. Modelled break-even was **5** operation queries for a focused setup and **184** for a full rebuild. The source-provenance composition produced the same known answers as the independent indexed comparator at comparable cost. The original study measured no energy, human development time or authoring tokens. [Experiment A](economy/a-results.json) · [Experiment B](economy/b_results.json) · [Composition contract](economy/b_seed.json)

Use the matching original GridAtlas export and Modular Star snapshot for full replay. The [public capture receipt](evidence/teleprint/larger-index.json) supplies selected resource locators, original input SHA-256 values and byte-range digests. Downloaded producer snapshots must match the receipt before historical parity is claimed. The moving [Modular Star release attachment](https://github.com/Ventusltd/stars/releases/tag/modular-star) may identify a different snapshot. Whole input files are large and may contain material outside this study. Supply inputs locally.

```text
python teleprint_index.py /path/to/capture.txt --index fresh-index.json
python experiment_a.py --capture /path/to/capture.txt --oracle fresh-index.json --output retrieval-rerun.json
python experiment_b.py --capture /path/to/capture.txt --database /path/to/modular.sqlite --index fresh-index.json --output provenance-rerun.json
```

Set the environment variable `SEED_STARS_DB` to the matching SQLite file for A and for the teleprint index command, or place it at `modular.sqlite` locally. Experiment A uses Windows working-set and CPU-cycle counters when available. The selected public receipt is smaller than the original full index. Use the original index for the historical logical-byte budget and compare new timings on their own measured basis. [Preservation manifest and original hashes](preservation.json)

## COSMIC ordinal addressing

Use Node.js 22 or later and a clone of COSMIC with commit `dbe20b06c1ac107e902b93354f8e8a37b0462ad0` available. Set `COSMIC_REPO` to that checkout, or put the checkout at `cosmic-source/`. The probe reads pinned Git blobs and needs no browser or network once the checkout is available.

```text
node rare_cosmic.mjs 17901 universe.json
node rare_cosmic.mjs
```

The full probe exercises a 37.93-billion-unit indexed hierarchy, a wafer layout, an out-of-range input and a malformed sector. The preserved production behaviour can return a parent after malformed child data. The local exact instrument refuses that result. [Evidence](economy/rare-cosmic.json)

## Evidence continuity

The [preservation manifest](preservation.json) records original and published digests, including the portable path adaptations and an explicit SQLite close for Windows replay. Benchmark results retain their original measurements. The capture index subsets and public historical summary record their reduced scope. [Neural Link research thread](https://github.com/Ventusltd/neural-link-between-agents/issues/104) · [Spider index](https://github.com/Ventusltd/spiders/blob/main/docs/SEED_KERNEL_LINKS.md)

## Next-stage results

[Read the validation, resource comparison and new composition results](NEXT_STAGE.md).

[Vocabulary candidate for VEDIC](VEDIC_CANDIDATE.md) exercises one command against the catalogue.

[Economical invention trial](next-invention/README.md) includes a working route comparison, an independent cost comparator, a rare arithmetic probe and two VEDIC shadow commands.
