# Reduce runtime work while preserving the cable screener’s contract

The projected route screener retains the original validation, installed-length gate, corridor rule, tie ranking and exact Git source checks. A numeric provider produces only the crossing, voltage and losses fields consumed by the screener. It leaves out component-level explanation strings that the public result never used. The original libraries and their permanent STARS identities remain the reference. The projection changes repeated computation while retaining the same initialization and source closure.

## Equivalence and negative controls

A differential replay against the reference delivered **92 exact JSON outputs** across the retained scenario, all crossing classes, both phase modes, five power factors and a numerical boundary. Ten malformed or out-of-range cases refused in both arms. The synthetic boundary uncovered a difference in the earlier independently written comparator. Its percentage calculation multiplies by 100 before division, which can overflow while the pinned division-first result is finite. The reduced path preserves the pinned operation order. The earlier benchmark still establishes parity for its own fixture. [Parity code](parity.mjs) · [Receipt](parity-receipt.json)

This evidence supports the screener's declared output and refusal behaviour on the tested vectors. The projected providers are internal and have no standalone equivalence claim for the full library API. A change to the producer pins requires review and fresh differential evidence.

## Resource comparison

Five fresh workers per mode took interleaved measurements. The same input, declared result and verified source load were used on both arms.

| Median | Reference | Projected |
| --- | ---: | ---: |
| Warm batch of 1,024 screens | 13.308 ms | 4.721 ms |
| Verified source setup | 65.405 ms | 68.312 ms |
| Peak Node process memory | 54.23 MB | 52.78 MB |
| Pinned payload bytes per setup | 27,794 | 27,794 |

The measured warm batch was **2.82 times faster**. Setup is effectively the same work, and the fixture cannot establish a general startup effect. The median Node CPU counter rounded both arms to 16 ms. Joules and human authoring savings remain unmeasured. The earlier standalone comparator timing came from a different trial and is retained separately. [Raw and summarized measurements](measured.json) · [Earlier comparison](../cable-screen/measurements.json)

## Reproduce

Use Node.js 22 or later and a checkout of Ventus Grid Engine with the pinned revision available locally. The tool verifies the three existing blobs. It uses no source archive scan.

```text
node invoke.mjs ../cable-screen/fixture.json /path/to/ventus-grid-engine
node parity.mjs /path/to/ventus-grid-engine
node measure.mjs /path/to/ventus-grid-engine new-measurement.json
```

## Related bounded investigations

- [COSMIC and Kuiper ordinal transfer](ordinal/README.md) verifies where local offsets fit and where global domains need wider arithmetic.
- [LEI-04 evidence sufficiency](sufficiency/README.md) exercises a two-measurement synthetic prototype for the newly documented research candidates.
- [VEDIC PR #39 base-drift check](vedic-drift.json) records a read-only merge simulation.
- [Projection contract and exact file digests](contract.json) bind these measurements to the reference and the projected implementation.
