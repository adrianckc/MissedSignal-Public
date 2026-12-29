# Indexed replay experiments · R3 and R4

**Decision — HOLD.** Both candidates reproduced the frozen reports. R4 made ordered five-run replays faster, but moving one inversion to the end of an otherwise ordered input exposed a repeatable slowdown. The default engine is unchanged. Neither patch is a release.

[香港繁體中文評估（R3）](R3/MissedSignal-Review-zh-HK.md) · [R4 驗證狀態](R4/STATUS.md) · [Original Windows experiment](https://github.com/adrianckc/MissedSignal-Public/blob/d64af5ff782c37f560b79d5252562dbaa8375c61/experiments/rust-indexed-replay/native-validation-summary.md)

## What changed

The [pinned engine](https://github.com/adrianckc/MissedSignal-Public/blob/62e0a0721015140ece2ae9b5a4f163abc98c57c2/engine.py) already indexes workloads with multiple executions and more than 1,000 event/run pairs. Both experiments add an optional startup setting, `MISSEDSIGNAL_REPLAY`. The setting only exists after applying one candidate patch.

| Mode | Behavior |
|---|---|
| `current` (default) | Keep the original routing policy. |
| `scan` | Use the existing direct scan for every replay. Unknown values also select this path. |
| `guarded` | Limit indexing to 32–16,384 events, still requiring multiple executions and over 1,000 pairs. R3 scans below six runs. R4 searches ordered evidence for two to five runs and uses a selection mask for broad partial windows on its general index path. |

The candidates preserve the open-left, closed-right time window, input order, trial semantics, observed outcomes and pair budgets. Each patch is based independently on the same commit. **Do not stack them.**

## Linux findings

Relative change in R4 guarded median replay time versus the unmodified pinned engine, in percent. Negative values mean lower elapsed time. These are synthetic experiments.

| Events × runs | Input | Round 1 | Round 2 | Round 3 |
|---|---|---:|---:|---:|
| 10 × 3 | Small | +0.6% | +6.2% | +0.3% |
| 1,000 × 5 | Ordered | −33.7% | −27.8% | −34.5% |
| 600 × 5 | Last two timestamps inverted | +76.4% | +84.7% | +80.6% |
| 1,000 × 250 | Shuffled, broad partial windows | −29.1% | −34.2% | −30.3% |
| 125,000 × 2 | Shuffled, sparse | −89.3% | −88.2% | −89.5% |

R4 first checks order in the few-run path. A late inversion can make it inspect almost the entire sequence before it starts a second scan. On the ordered five-run case, peak traced Python allocations were 91,481 bytes against 18,121 bytes for the historical scan. The 73,360-byte increase exceeded the 64 KiB allowance, even though it was below the current engine's 123,561 bytes.

- [Round 1, including memory](R4/evidence/linux-1.json) · [Round 2](R4/evidence/linux-2.json) · [Round 3](R4/evidence/linux-3.json) · [Integration timings](R4/evidence/linux-integration.json)
- [R3 test log](R3/linux-tests.log) · [R4 test log](R4/linux-tests.log) · [Frozen reports](https://github.com/adrianckc/MissedSignal-Public/blob/62e0a0721015140ece2ae9b5a4f163abc98c57c2/benchmarks/indexed-replay-v100-sha256.json)
- Both candidates checked 3,131 frozen reports and ran 64 targeted tests per mode. The separate historical prototype comparison checked 3,089 reports. These totals overlap.
- The Linux measurements used Debian 13, Python 3.12.16 and a reconstructed subset of the source tree. Dependencies differed from the pinned CI environment. R4 used CPU affinity. Some integration and benchmark runs overlapped. Inspect the raw flags for latency and memory failures.
- Native Windows validation of these candidates and complete pinned CI acceptance remain outstanding. The earlier Windows prototype and v1.0.1 results cannot establish R3 or R4 performance. Replay timings exclude parsing and serialization.

## Reproduce in a disposable copy

Use a full local Git clone containing the pinned [main commit](https://github.com/adrianckc/MissedSignal-Public/commit/62e0a0721015140ece2ae9b5a4f163abc98c57c2) and [historical scan](https://github.com/adrianckc/MissedSignal-Public/commit/66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80). Use an isolated Python 3.12 environment with the pinned main requirements. Run the commands below from this directory, substituting actual paths. Output folders must be new and outside the source repository.

```sh
python -B R3/verify.py --repo /path/to/MissedSignal-Public --out /path/to/results/r3
python -B R4/verify.py --repo /path/to/MissedSignal-Public --out /path/to/results/r4
```

On Windows use the same commands with quoted Windows paths. Each runner creates a temporary local clone, checks the patch, runs tests and records measurements. The original source tree stays untouched. Use a new output folder for each round. The optional `--quick` check skips parts of formal validation. Inspect both `checks.log` and `measurements.json`. A measured threshold failure returns 2. Missing results or exceptions mean incomplete testing.

For independent integration checks, run [integration.py](R4/integration.py) from a disposable R4-patched source root with `--baseline` pointing to a separate, unmodified pinned source tree and `--out` pointing to a new JSON file. Only synthetic data and a temporary loopback service are used. Run this separately from timing trials.

## Interpretation

Compare each mode with its own reference. The median allowance is the larger of 5% and 1 μs. The p95 allowance is the larger of 10% and 3 μs. These p95 values are calculated from timed batch means. The first round also compares peak process memory and traced allocations in separate measurements. Inspect [R4 gate definitions](R4/measure.py) for the complete per-case checks.

The next experiment should bound the cost of late disorder and avoid copying event tuples. Evaluate a scan-only fallback independently before considering a change to default behavior. No live SIEM data or deployment is required.
