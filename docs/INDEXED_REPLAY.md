# Indexed replay (v1.0.1)

For more than one run and over 1,000 event/run pairs, MissedSignal sorts event
timestamps once per replay, uses binary search for each (start, end] window,
then restores original input order before applying the existing classification
logic. Small/single-run workloads use a direct scan. No Rust or new runtime
dependency is required. The unchanged validation caps remain 500 executions per rule and 250,000
event/run pairs per rule and across related rules.

The index changes candidate lookup only; timestamp precision, missing/reversed
visibility, explicit estimate mode, threshold, run status, observed alerts and
tickets, diagnostic and trial verdicts retain the original semantics. All
reports retain schema version 1, with only the release label changing.

## Regression evidence

Install the source checkout's development/test profile (`requirements.txt`), then run `python -m unittest -v` and `python benchmark.py --check`.
`test_indexed_replay.py` verifies canonical full-report SHA-256 digests frozen
before the implementation changed, from v1.0.0 source commit
`66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80`, excluding only the release label.
The 3,131 cases cover all 17 public examples, 3,072 rule/profile evaluations,
40 generated mixed-clock/visibility/order cases and two near-cap workloads.
A separate direct linear membership oracle covers 254 deterministic selector
cases including ties and microsecond boundaries. API/CLI and pair/run caps
are checked through the real Python entry points. The existing 188-test
suite and benchmark gates remain unchanged.

The new interview archive and PDF briefs are versioned v1.0.1. Earlier
published samples and v1.0.0 interview files remain historical examples and
are not performance claims for this release.

## Synthetic Windows replay-only timings

| Workload | Original scan median | Candidate median | Original / candidate |
|---|---:|---:|---:|
| small (30 pairs) | 0.0186 ms | 0.0194 ms | 0.96× |
| sparse-pair-cap (250,000 pairs) | 15.5705 ms | 1.5728 ms | 9.90× |
| dense-pair-cap (250,000 pairs) | 19.0831 ms | 5.3949 ms | 3.54× |

Single Windows workstation, Python 3.14.0. Nine alternating warmed runs; each
output matched the pinned original. This times replay after input normalization,
not API, validation, serialization, PDF or UI. Other host activity was not
excluded. The tiny case is effectively unchanged at this resolution; no
memory or universal performance claim. [Raw timing samples](../benchmarks/indexed-replay-v101-windows.json).
Reproduce offline with `python benchmark_indexed.py` from this Git checkout.

## Rollback

The v1.0.0 source commit above remains available. Rebuild from a separate
checkout using the original setup instructions. The app remains an offline,
single-user synthetic lab; passing these tests does not establish live SIEM
accuracy or alert delivery.

The earlier [experimental comparison](https://github.com/adrianckc/MissedSignal-Public/tree/experiment/rust-indexed-replay/experiments/rust-indexed-replay)
found its Python index faster than a Rust CLI on measured synthetic Windows
workloads. This formal release does not include the experimental Rust code.
