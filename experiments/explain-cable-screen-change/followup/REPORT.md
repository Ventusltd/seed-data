# Persistent verification follow-up

The [original experiment](../original/REPORT.md), its frozen acceptance contract, both original implementations and the raw measurements were archived byte for byte in SEED commit **f2dcafe64a5a41a8a44704a52f435e313ae46d64**. The original creation verdict stands. This follow-up measures verification work after Python is already running.

## Result

| Median, joint-change case | Persistent, verify every call | Persistent, reuse by digest and version |
| --- | ---: | ---: |
| Startup to ready adapter | 214.58 ms | 208.74 ms |
| First explanation | 9.80 ms | 8.95 ms |
| Eight repeated explanations | 38.46 ms | 2.98 ms |
| Full prototype verifications in eight repeats | 8 | 0 |
| Evidence payload bytes hashed in eight repeats | 1,832 | 1,832 |
| Evidence payload bytes reread by the full prototype in eight repeats | 1,832 | 0 |

Median repeated time fell by **35.49 ms per batch of eight**, or about **4.44 ms per explanation** on this fixture. Both arms start the same worker and verify on the first request. Full verification includes the prototype's temporary evidence bundle, file reread and decision logic. The cached arm still validates the incoming manifest and actual evidence bytes. The trial includes five fresh workers per mode, interleaved. Startup includes Node module initialization and verified Git source loading from inside the worker. The raw receipt reports each sample. Energy, general workload performance and cross-process cache behaviour were outside this trial. [Raw measurements](measured.json)

## Refusal evidence

Both modes returned the seven frozen golden answers and refused the five malformed inputs. After priming a cached answer, the control changed one evidence body to a different value of exactly the same size. It retained the original version, manifest and declared digest. Both modes refused it as **Changed evidence payload**. Submitting the original bytes again recovered the original result. A separate request with the same manifest digest and a different version incurred a full verification.

The process-local cache keys the validated manifest digest and explicit evidence version. The manifest binds each selected body's hash and a scope digest of the declared case. The worker hashes each presented body before consulting the cache. The pinned prototype, predicate rules, as-of time and budget are fixed for that process. For legislation research, reuse would likewise need to bind the exact provision, applicable version, scope, date and evidence to the decision. The synthetic protocol establishes cache behaviour and says nothing about the legal sufficiency of a source.

## Reproduction

Use Node and Python 3.11 or later. Set `EXPLAIN_ENGINE` to a local checkout containing Ventus Grid Engine revision `00c5df92cf0c714f3e7e9824dcd170c634ce7d76`. Set `EXPLAIN_PYTHON` to the Python executable if needed. From this directory run `node trial.mjs fresh-measured.json`.

[Trial driver](trial.mjs) · [Persistent adapter](worker.py) · [Original artifact manifest](../original-manifest.json)

