# Economical invention trial

## A working engineering composition

The cable-route option screener combines the existing route-obstacle, corridor and voltage-loss instruments. Give it one electrical scenario and several options with declared crossings. It returns a corridor estimate or explicit refusal, a crossing schedule, voltage drop and losses where installed length is supplied, and any ties for lowest calculated loss. A corridor estimate never supplies the electrical length. The tool preserves an open-water corridor refusal while allowing an electrical calculation from a separate, compatible installed-length input.

In the synthetic acceptance case, a declared 30 m railway crossing plus setbacks produced a **60 m** trenchless allowance. A 1,000 m declared installed length produced **44 V**, **4.4%** and **4,000 W** at the supplied single-phase conditions. The open-water option refused the highway estimate and calculated **6,000 W** from its own installed length. A short map-only option left electrical results pending. Another option tied for the lowest loss. This is concept screening under declared assumptions. Route selection, consent, cable sizing, thermal performance and fault performance have separate requirements. [Fixture](cable-screen/fixture.json) · [Known answers and refusals](cable-screen/route-screen.test.mjs) · [Instrument contract](cable-screen/instrument.json)

Pin the Ventus Grid Engine checkout to **00c5df92cf0c714f3e7e9824dcd170c634ce7d76**. The loader checks only the three selected Git blobs against tablets **2689, 2675 and 2692**. The published kit supplies the assembly and provenance without carrying copies of those library modules. Run with Node.js 22 or later.

```text
node cable-screen/route-screen.mjs cable-screen/fixture.json /path/to/ventus-grid-engine
node cable-screen/benchmark.mjs /path/to/ventus-grid-engine fresh-measurements.json
```

Set `VENTUS_ENGINE_REPO` to the checkout and run `node --test cable-screen/route-screen.test.mjs cable-screen/baseline.test.mjs` for the bounded controls.

## The independent comparator was cheaper in this trial

A second agent implemented the same output and refusal contract independently from the public requirements. The two arms returned the same benchmark result, and comparative tests also checked dual phase modes, geometry, source refusal and invalid inputs. Seven interleaved fresh workers per arm measured first invocation and a warmed batch of 1,024 invocations.

| Median | Composed | Independent |
| --- | ---: | ---: |
| First result including in-process dependency setup | 72.78 ms | 2.87 ms |
| Whole worker elapsed time, including warm-up and 1,024 calls | 189.47 ms | 97.86 ms |
| Warm batch | 13.50 ms | 2.63 ms |
| Peak Node working set | 54.44 MB | 46.36 MB |
| Shared JSON input | 895 bytes | 895 bytes |
| Explicit pinned dependency bytes read on setup | 27,794 | 0 |

The composed arm pays for exact dependency loading and richer component routines. Both had the same measured result contract; Git verification is additional work specific to reuse. The warm disadvantage remained after setup. Node CPU counters were too coarse for a useful independent-arm median on this host, and the Git child was outside those counters. The receipt keeps every sample and states its I/O accounting limits. [Measured comparison](cable-screen/measurements.json)

First observed syntax milestones took **63 seconds** from the composed arm's implementation boundary and **32.8 seconds** from the independent arm's boundary. These wall measures include different work, including provenance wiring on the composed side. They do not establish a causal effect on creation effort. Both timed arms used zero human interventions and inference calls. Authoring tokens and human working time were unavailable, and there was no validated energy measurement. This is a falsifiable result: on this small application, assembly reuse delivered exact evidence and a working result with a measured runtime cost. It did not demonstrate cheaper creation. [Composition authoring receipt](cable-screen/authoring.json) · [Independent authoring receipt](cable-screen/baseline-authoring.json)

## One rare mechanism

The particle-physics drawing engine derives exact fixed-point phase words from unsigned ordinal IDs using 16-bit limbs. The probe evaluated **500 bytes** from a pinned **7,909-byte** source blob and matched a BigInt oracle on **324 high-word products and 18 phase addresses**, including the boundary where float32 aliases integers **16,777,216** and **16,777,217**. It caught an altered multiplier and refused invalid slots before opening source. The bounded evidence is exact arithmetic in Node, with renderer and GPU behaviour outside its scope. STARS tablet **6082** identifies the same source blob at a recorded historical placement. [Proof](rare/rare-limb.mjs) · [Receipt](rare/rare-limb.receipt.json) · [Exact source provenance](rare/rare-limb.provenance.json)

## VEDIC

[Draft PR #39](https://github.com/Ventusltd/vedic-/pull/39) takes **FIND CAPABILITY** to VEDIC's existing review process. It proposes row 95 for review. VEDIC executable package admission and owner approval are separate gates.

The tested **COMPOSE INSTRUMENTS** and **VERIFY RESULT** shadow commands operate on the pinned captured-state comparison only. The first checks typed inputs, ordered dependencies, code digests and evidence budgets before invoking the known recipe. The second replays it and checks the canonical receipt digest. Eleven independent fixture tests include a changed mechanism, tampered evidence, and different claims for selected and whole-input verification. [Commands, contracts and reproduction](vedic-commands/README.md) · [Receipt](vedic-commands/receipt.json)

The application and rare probe can be indexed using `seed_discover.py build` with the existing two next-stage `--record` flags and additional records `next-invention/cable-screen/instrument.json` and `next-invention/rare/rare-limb.record.json`. The original 28 records remain the reproducible base of the catalogue.

