# Heuristic Learning pilot (offline, not a product release)

Design principle: AI proposes a small, explainable change from observed failures; the existing deterministic engine, independently specified labels, a frozen holdout and a strict regression gate determine whether it is eligible for review. Ship no LLM dependency. Do not deploy or modify the approved rule from this experiment.

2027-01-02, base 751aa6d0df90f3a31360f15f55986008f3b96cba. The new fixtures are synthetic, single scoped-identity authentication cases, authored and assessed in one assistant session. They are not independently collected production or blinded human-reviewed evidence. Group 12 adapter encodings per scenario, not 12 independent samples. Holdout generated and hashed before running development; variant set fixed after development, before first holdout run. No tuning against holdout. A fresh holdout is required for any follow-up candidate.

- Existing R3: 10 minutes, 3 failures, explicit approved exercise exclusion.
- Simple control: 15 minutes, same rule; development recovers slow failure but adds benign retry FP.
- AI suggestion: use 12 minutes, same rule: recovers the development incident without its spread-out benign retry. Only lookback changes.
- Holdout: 15 scenario families (7 incident cases with conclusive ground truth, 6 benign, 2 intentionally unknown), 180 encoded replays/variant. R3 2 TP/5 FN, 6 TN/0 FP, 2 unknown. Naive 15 min: 6 TP/1 FN, 4 TN/2 FP, 2 unknown. HL 12 min: 5 TP/2 FN, 5 TN/1 FP, 2 unknown. Repeated event hits across 12 profiles: 36/72/36 respectively. These are repeated matching events, not duplicate alert counts.
- Legacy seven families: all three variants pass 7/7. Holdout disproves promotion: 12-min window adds one benign retry FP; 12 profile regressions. **REJECT**, retain R3. Ingestion delay remains a miss; changes to visibility/scheduler would require separate evidence. 12-minute candidate does not prove real-world accuracy or superiority. No live alert verification. No actual production data, LLM runtime calls, vendor connectors or rule deployment.
- Future proposal should add a trustworthy, independently sourced context field only if there is real evidence for its provenance; never assume a self-asserted benign flag is true. No new tuning on this holdout.
- Runtime times in JSON are three-run median wall times on local Windows, not controlled performance claims; logic complexity unchanged, no new predicates.

Reproduce from repo root using existing dependencies:
```sh
python experiments/heuristic-learning/freeze_fixtures.py
python experiments/heuristic-learning/compare.py development
python experiments/heuristic-learning/compare.py holdout
python experiments/heuristic-learning/compare.py legacy
python experiments/heuristic-learning/gate.py
python rulebook.py check --require-approved
```
The generated gate verifies a rejected candidate; it is not approval, deployment, or an independent human reviewer.

CI: `python -m unittest -v test_heuristic_learning` replays all three suites against frozen semantic evidence (ignoring incidental elapsed time) and verifies the recorded rejection without rewriting fixtures or result JSON.
