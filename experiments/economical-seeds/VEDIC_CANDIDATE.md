# VEDIC invocation candidate

VEDIC can give a human-readable command to a whole SEED instrument. SEED supplies the contract, dependency closure and evidence. STARS supplies permanent source identities, COSMIC supplies sparse addressing where needed, CVAA checks known failure cases, and Spiders exposes the relationships.

At the pinned VEDIC head the public dictionary has **94 entries**, ending with **ESTIMATE SOLAR LOOP AREA**. The execution-binding table contains an admitted binding for **ORIENT**. That separation matters: plain-English description, deterministic resolution, verified execution and package admission are different evidence states. The producer consumer workflow remains a once-daily 03:37 UTC discovery path. This candidate uses the already curated SEED index and has no scheduled job. [Pinned dictionary](https://github.com/Ventusltd/vedic-/blob/7f73db3d896bd49f5d35d4017fc9b33b19e98f0d/data/dictionary.json) · [Semantic compiler contract](https://github.com/Ventusltd/vedic-/blob/7f73db3d896bd49f5d35d4017fc9b33b19e98f0d/docs/SEMANTIC-COMPILER.md) · [Recorded consumer run](https://github.com/Ventusltd/vedic-/actions/runs/46003928731)

## Exercised candidate — FIND CAPABILITY

The shadow adapter normalizes command case and whitespace, accepts a typed request, and resolves the objective only against the bounded SEED catalogue. It returns demonstrated candidate contracts with evidence locators. Unsupported objectives return an empty result. Unbound commands and malformed requests refuse before querying. This is a local proof of the candidate contract awaiting VEDIC admission and an independent acceptance review.

Run from the kit directory after building the catalogue. Write a request file containing `{"objective":"verify a captured component against exact historical source","limit":1}`.

```text
python vedic_candidate.py "FIND CAPABILITY" --input request.json
python -m unittest test_vedic_candidate.py
```

[Vocabulary probe](vedic_candidate.py) · [Acceptance and refusal fixtures](test_vedic_candidate.py)

## Further proposed commands

| Command | Narrow meaning to test before admission |
| --- | --- |
| RECONSTRUCT INSTRUMENT | Recover a pinned instrument's declared source, dependencies and witness. Prove the required assembly, including missing-input refusal. |
| COMPOSE INSTRUMENTS | Invoke a compatible, explicitly verified composition. Check types, units, preconditions and evidence before execution. |
| VERIFY RESULT | Replay the appropriate proof against named inputs, and return a bounded result with defects and unknowns. |
| MINIMISE COMPUTATION | Compare eligible verified routes under a stated resource and accuracy budget. Report insufficient evidence where there is no measured comparison. |

Start with one reviewed command, a typed contract, a pinned SEED record and digest, and CVAA refusal evidence. Allocate any permanent VEDIC identity through its own admission process once the execution package passes independent review.
