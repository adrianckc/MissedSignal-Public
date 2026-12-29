# Indexed replay policy validation for v1.0.2 · 2026-12-29

**The v1.0.2 review recommended keeping the [existing replay policy](INDEXED_REPLAY.md).** This historical evaluation tested [commit 62e0a07](https://github.com/adrianckc/MissedSignal-Public/commit/62e0a0721015140ece2ae9b5a4f163abc98c57c2) with the v1.0.2 engine. Both proposed alternatives preserved report contents and met the memory limits, but both failed repeatable latency checks. Neither mode shipped in v1.0.2. This review did not test v1.1.0.

## What changed in the experiments

- **Fallback only.** Keep the current selection policy by default and allow an operator to disable indexing at startup. On Ubuntu under WSL2, the fallback took 8.2% longer at p50 than the v1.0.0 scan for 2,000 events and one run. It exceeded the limit in all three rounds and the retest.
- **Optional guarded mode.** For eligible inputs with 32–16,384 events and two to five runs, use binary search if at least half the input forms an ordered prefix, then check the remaining events in input order. With more runs, use the existing index and filter out nonmembers for wide windows. Outside those event counts, scan.

## Where guarded mode helped and hurt

Each cell shows **v1.0.2 → guarded** in milliseconds per replay. Values are the median of three round medians. Lower is better. Timings include index construction and output creation, with inputs already normalized.

| Synthetic workload | Windows 11 | Ubuntu 24.04 on WSL2 |
|---|---:|---:|
| 1,000 ordered events × 5 runs | 0.09142 → 0.06074 | 0.08013 → 0.05248 |
| 600 events, last two swapped × 5 | 0.06484 → 0.04606 | 0.05697 → 0.04017 |
| 1,000 events, middle pair swapped × 5 | 0.09722 → 0.16688 | 0.08557 → 0.14609 |
| 125,000 shuffled events × 2 | 67.81260 → 9.60980 | 58.31608 → 7.82106 |
| Holdout of 21,540 events, 1% displaced × 9 | 2.59550 → 6.27280 | 2.27522 → 5.10436 |

The middle swap left roughly half the events to check again for every run. The holdout exceeded the event cutoff, so guarded mode scanned a nearly ordered input nine times. Both cases exceeded the p50 and p95 limits in all three rounds and a separate retest on both platforms.

For the 1,000 × 250 sparse and dense workloads, guarded mode met the 2× and 1.5× speed targets against the [v1.0.0 scan](https://github.com/adrianckc/MissedSignal-Public/commit/66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80). Both workloads already use the index in [v1.0.2](https://github.com/adrianckc/MissedSignal-Public/commit/62e0a0721015140ece2ae9b5a4f163abc98c57c2). Guarded p95 exceeded the v1.0.2 limit in two of three rounds for each workload on WSL2.

## Evidence and limits

- One workstation, native Windows 11 with CPython 3.12.9 and Ubuntu 24.04 under WSL2 with CPython 3.12.3. Native Linux and Windows Server were outside this run.
- 52 synthetic workloads including five held out before the final revision. Each round used 31 warmed batches with rotating order. The replay limits were the greater of 5% or 1 µs added at p50 and the greater of 10% or 3 µs at p95. A repeated breach on one workload was sufficient to reject a candidate.
- The full unit suite and `python benchmark.py --check` passed. Checks covered 3,131 frozen reports, 254 selector cases and 10,000 randomized cases. Same-release comparisons included every field. Cross-release comparisons excluded only the release labels.
- Memory checks used three fresh processes per workload and mode. After warm-up, each mode completed 1,000 loopback HTTP requests within the 4 MiB RSS growth limit. CLI, TestClient and HTTP latency were measured separately from replay.

These measurements cover synthetic data on one host. They cannot establish production SIEM performance or alert delivery. The existing [regression tests](../test_indexed_replay.py) and [replay benchmark](../benchmark_indexed.py) cover the shipped implementation. The experimental patches and raw run logs are excluded from this summary.
