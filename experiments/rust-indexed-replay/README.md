# MissedSignal indexed replay experiment (prototype, not a release)

Source baseline: adrianckc/MissedSignal-Public, commit 66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80.
Existing source attribution and PolyForm Noncommercial license are preserved. Original repository, UI, API and engine remain unchanged. The experiment uses the checked-out repository root as its 65-file verified baseline; no duplicate baseline files, employer data or live data are added.

## Design
Timestamp index and binary searches select precisely (start,end] and restore original event order. The opt-in Rust CLI handles window selection only; the original Python engine retains decision logic and reporting. The 250,000 pair / 500 run caps remain; 16 MiB native stdin limit. Native IDs use integer microseconds and ordinals. Use verification mode until any future integration passes all gates.

## Windows verification (2026-12-28)
- Cargo 1.101.0 test and release build: PASS (4/4 unit tests).
- 65 Git blob SHA-1s verified before and after.
- Original, indexed Python and Rust-backed upstream tests: each 60/60 PASS.
- Indexed Python and Rust each 254/254 selector cases and 3,089 complete report comparisons with identical results.
- Native release executable rejected four malformed/oversized inputs with exit 2, no stdout, expected error.
- Actual median replay-call timings (ms): 30 pairs: 0.021 / 0.044 / 9.633; sparse 250k: 15.454 / 2.371 / 13.921; dense 250k: 19.060 / 9.259 / 24.854 (original Python / indexed Python / Rust CLI).
- Rust CLI slower than indexed Python on all three, including process overhead. Native memory and Linux not measured. These are synthetic controls, not live detection performance and not whole API latency.

**Recommendation:** retain original Python. Evaluate indexed Python separately as a candidate. No Rust replacement/integration is recommended. A future Rust native-extension design may avoid process startup overhead but has not been built or tested.

## Local verification
Use a Python environment with the root `requirements.txt` installed and an existing Rust toolchain/linker. Start from a clean checkout of this experimental branch (retain original Git bytes; do not convert line endings for the validated baseline files). From repository root:
```powershell
cd experiments/rust-indexed-replay
cargo test --offline
cargo build --release --offline --locked
python validate.py --repo ../.. --rust-bin ./target/release/missedsignal-replay-prototype.exe --output new-results.json
```

For Linux/macOS replace the binary path with ./target/release/missedsignal-replay-prototype and python with python3. Linux/macOS native tests have not run. Use a new result name to retain actual results.

See [native-results.json](native-results.json) and [native-validation-summary.md](native-validation-summary.md) for detailed verified Windows results. No compiled binaries, caches, private files, or temporary helper scripts were published. Existing repository terms and attribution are preserved: [LICENSE](../../LICENSE), [NOTICE](../../NOTICE), [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). This branch is an experiment only, not a release or integration.
