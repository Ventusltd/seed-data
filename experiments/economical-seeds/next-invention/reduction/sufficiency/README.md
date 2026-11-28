# IDENTIFY MISSING EVIDENCE

This LEI-04 prototype evaluates two declared predicates for a fictional sealed bench. It asks whether peak force is at least 12 N and leak volume is at most 3 mL. The values are fixture thresholds. The result covers evidence sufficiency for these two measurements. [Pinned SEED contract](https://github.com/Ventusltd/seed-data/blob/dc090ecd3b9b51a2df2589bf0779415bb4f607c8/11_LEGAL_ECONOMIC_INFRASTRUCTURE_SEEDS.md#lei-04--evidence-sufficiency--identify-missing-evidence) · [Pinned CVAA study](https://github.com/Ventusltd/cvaa/blob/e76cd6cf89fd475e6fb291b399af10289b3ee8c3/studies/20261127-legal-economic-seed-regression-contract.md)

## Inputs and output

The request names question `synthetic-sealed-bench-v1`, the subject, a whole-second UTC `as_of`, `max_age_seconds`, `max_payload_bytes` and the expected `manifest_sha256`. That expected hash is a trusted input. It binds the supplied index bytes and says nothing about how the index was authorised.

The manifest schema is `seed.synthetic-bench-evidence.v1`. It contains a matching subject and an evidence list. Each row gives an `id`, `metric`, `source` locator and `state`. Observed rows also give a UTC `observed_at`, a bundle-relative `path`, a payload `sha256` and a byte count in `bytes`. Payloads bind the subject, metric, time, whole nonnegative integer `value` and exact `unit`. The bundle should stay stable during evaluation.

Each predicate returns supported, contradicted or unknown with its witnessed evidence and targeted unresolved states. Both supported and contradicted predicates can be determinate. `evidence_sufficient` means both questions could be answered. The report preserves zero as an observed value and treats missing, stale, future, unsearched, withheld, invalid and conflicting evidence distinctly.

## Work bound

The manifest is read once. The implementation skips unrelated, stale and future rows before body access. Explicit omissions block the affected predicate before it opens any body. Exact replicas with matching digest, size and timestamp coalesce after one verified witness. For an independent eligible evidence group, the prototype stops at an unrecoverable group failure or a witnessed value conflict and records later IDs as deferred. Each opened body counts against the common byte cap. This read bound is relative to the supplied index and its declared completeness.

## Reproduce

Use Python 3.11 or later. The test suite creates and disposes of compact synthetic fixtures.

```text
python -B -m unittest -v test_identify_missing_evidence.py
python identify_missing_evidence.py --request request.json --manifest manifest.json --bundle evidence-bundle
```

The [receipt](receipt.json) records scope, exact source hashes and observed work counts. The research candidate awaits independent review and any later admission decision.
