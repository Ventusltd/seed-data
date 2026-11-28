# EXPLAIN CABLE SCREEN CHANGE

**Verdict.** Reuse did not save observed build time for this task. Two separate AI builders reached their first runnable versions in 84 seconds for reuse and 46 seconds for standalone. Both passed the same frozen acceptance contract. Reuse brought the existing screener's source checks and the evidence prototype's refusal logic, but mapping the prototype from its sealed-bench question to simple input completeness added integration work. This is one trial with different builders, so the result does not isolate a general effect of reuse.

## The question answered

In the joint-change fixture, installed length increased from **1,000 to 1,500 m** and current from **100 to 200 A**. The model's voltage drop increased from **44 to 132 V** and losses from **4,000 to 24,000 W**. Starting from the before case, a length-only replay produced **66 V and 6,000 W**. A current-only replay produced **88 V and 16,000 W**. These controlled results answer what each isolated change did at the baseline. They leave the joint change without a unique attribution. Omit installed length and the affected result stays unavailable.

## Creation and execution

The first recorded experiment action was **00:13:15 UTC**. The [acceptance contract](acceptance.json) was frozen before construction at approximately **00:13:56 UTC** and issued to both authors. SHA-256 **0dc63a1b98d1606eaf642b681f153e660d9adfb0075c2327cc34c4c742adfcbf**. Each authored a different implementation independently.

| Creation measure | Reuse | Standalone |
| --- | ---: | ---: |
| Start of arm | 00:13:56 | 00:13:56 |
| Initial source/tools ready | 00:15:09 | 00:14:42 |
| First observed working example or runnable build | 00:15:20 | 00:14:42 |
| First observed acceptance, including each arm’s verification work | 00:15:55 | 00:15:06 |
| Build retries or corrective code edits before the first acceptance | 0 | 0 |
| Human interventions after freeze | 0 | 0 |

Milestones are elapsed wall-clock observations, including tool work and agent reasoning. The standalone milestone at 00:14:42 records syntax and runnable source. The reuse first-result milestone additionally includes an actual invocation of both instruments. The reuse arm also authored the shared harness during its acceptance interval. That makes the 119 versus 70 second totals descriptive rather than a matched timed comparison. Authoring and adaptation for both reuse files occupied the combined **73-second** interval from arm start to initial source readiness. Adapter-only time was not separately clocked. The standalone builder recorded **34 seconds** of initial implementation after reading the contract. Neither arm needed debug rework before acceptance. Both arms were subsequently checked together by the same harness. [Independent authoring receipt](standalone-authoring.json) · [Shared acceptance receipt](checked.json)

| Runtime median, joint case | Reuse | Standalone |
| --- | ---: | ---: |
| Initialization inside fresh Node worker | 74.03 ms | 1.18 ms |
| First explanation, after initialization | 143.19 ms | 0.344 ms |
| Eight repeated explanations in the same Node worker | 1,119.19 ms | 0.168 ms |

Five interleaved fresh Node workers per arm. Each worker checked the same golden result on every timed invocation. The repeated reuse interval includes launching Python and writing and verifying the temporary evidence bundle each time. Standalone runs its fixed formula in-process. These figures compare the two shipped implementations on this fixture. Per-arm inference counts and tokens were not exposed for authoring. Each implementation had one AI authoring session and zero model calls during timed invocations. Human working time and energy were not measured. [All raw timing samples](measurements.json)

## What the evidence prototype contributed

[The adapter](evidence_adapter.py) keeps the existing evidence processing code and changes its question and metrics inside an isolated process. It maps declared length presence to two typed binary facts, one per case. Absent lengths become explicit omissions. The adapter creates a digest-bound manifest and supplies it to the verified prototype with a payload budget. The explanation then checks that the evidence sufficiency result agrees with the screener state. These are observations about the supplied fixture, not independent evidence about an installed route. Causal evidence comes from the controlled model replays.

The existing prototype's original predicates are hardcoded for a sealed bench. Reuse required a Python adapter, binding new predicates, translating missingness, manifest construction, and Node-to-Python transport. The standalone implementation directly checks the same required fields and applies the same causal boundary. In this simple two-fact question, the generic evidence machinery did not establish a stronger claim and added runtime work. [Reuse implementation](reuse.mjs) · [Standalone implementation](standalone.mjs)

## Acceptance, failures and source pins

Both arms returned the seven exact descriptions, refused all five malformed inputs, and passed the same joint CLI and invalid CLI checks. The refusal fixtures cover implausible length under the frozen fictional geometry, explicit null, zero current, a numeric string, and a request to assume length. No golden fixture or refusal test failed in the first shared run. The independent builder additionally ran five boundary checks. This contract covers a fictional cable with defined input ranges and constants, not field investigation of actual physical causation.

The reused paths are pinned to SEED commit **8e9a5a13630fb3061a2ab97c5c205ac888a528ea**. Their existing SHA-256 values are verified by the adapters. The engine dependency is Ventus Grid Engine revision **00c5df92cf0c714f3e7e9824dcd170c634ce7d76**, STARS tablets **2689, 2675, 2692**. The prior loader validates their three Git blobs before evaluation.

| Reused source | SHA-256 |
| --- | --- |
| Projected screener | e3ac6314fcefc1351c6c6b3c569e630bf96f6160d66f8392c7a3f7ad36615c3f |
| Route screener and source loader | 315ab43679156e2ba19516e7d76526bbd305dc78bf2a02ed8094cb760139f7b8 |
| Missing-evidence prototype | 4e1460f1064550367492463e907ce4e0d7e9b6af630783ebfcb3426e3e551a2b |

## Reproduce locally

Keep the pinned SEED checkout in the adjacent `reduction-publish` directory. Use Node and Python 3.11 or later, and set `EXPLAIN_ENGINE` to a local Git checkout containing the engine pin and `EXPLAIN_PYTHON` to the Python executable where needed. Run from this directory.

```text
node reuse.mjs joint.json
node standalone.mjs joint.json
node check.mjs reuse.mjs standalone.mjs
node measure.mjs new-measurement.json
```

