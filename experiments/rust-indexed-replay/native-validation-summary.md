# MissedSignal Rust replay prototype — Windows native validation

Date: 2026-12-28 (HKT)
Environment: Windows 11 build 26300, AMD64, 32 logical CPUs.
Rust/Cargo 1.101.0, Visual Studio 2022 MSVC x64 Build Tools v17.14.20, Python 3.14.0, FastAPI 0.128.8, Pydantic 2.12.5. Existing tools only; no installation.

Scope: isolated new validation folder; source baseline public adrianckc/MissedSignal-Public commit 66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80. Baseline files were reconstructed from the pinned public Git revision and verified against the source hashes. Prototype source byte hashes are listed below. Verified 65 Git blob SHAs before and after execution. No original repo, UI, API, engine, or GitHub changes were made during the test. No source fixes needed.

Commands executed and exit codes (isolated bundle layout; branch instructions are in [README.md](README.md)):
- cargo test --offline: 0; 4/4 Rust unit tests.
- cargo build --release --offline --locked: 0.
- python validate.py --repo ../baseline --rust-bin ./target/release/missedsignal-replay-prototype.exe --output native-results.json: 0.
- Release executable invalid header, invalid UTF-8, input >16 MiB, pair cap exceeded: all exit 2, stdout empty, expected stderr message.

Full validation: original Python 60/60; indexed Python 60/60; Rust-backed Python 60/60. Independent selector cases Python indexed and Rust each 254/254. Full reports exactly match for both candidates, 3089/3089 (17 example cases + 3072 labeled synthetic rule evaluations). Rust parity run 30.175 s; Python indexed 0.412 s.

Median replay-call elapsed milliseconds, nine alternating timed samples, same result checks:
| workload | original Python | indexed Python | Rust CLI |
| --- | ---: | ---: | ---: |
| small (30 pairs) | 0.021 | 0.044 | 9.633 |
| sparse (250000 pairs) | 15.454 | 2.371 | 13.921 |
| dense (250000 pairs) | 19.060 | 9.259 | 24.854 |

Rust CLI is semantically correct on these synthetic controls but slower than the indexed Python comparison in all three workloads. Do not replace Python based on this experiment. No memory measurement, no whole API latency measurement, and no live SIEM data. Linux/macOS native validation not performed.

Source SHA256 (native copies):
Cargo.toml 085ec7a1fa445a94e5b3370417162582fa0d98af2d224773596b09f548a94611
main.rs f318cc60731b052f244dde6c6c340fb87b80b30826ebfce7d4627fb458e65fb9
indexed_replay.py 578b455c8c2e059ebb443c7208a926f3f28d100f6e7158525f6de34bb1a679c8
validate.py 0a1ea6f4ae1cb4bde5776b088d82e44c19e1f520d7b8ad2ebf4f7dbd0398e6d2
base_manifest.json 9b1ab0eea0b8c56deadb99819b7830821919ada4f7d282e0619a7bb4005e4b71
native-results.json 84c75d05a257630db8ee4199eebf966af3de2562cb6c2abdf7f7cf6a52210daa
