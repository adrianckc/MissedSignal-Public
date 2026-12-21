# MissedSignal regression results

128 labeled cases · 12 profiles · 3072 rule evaluations

Quality gates: PASS

The table counts each case once on the first profile. See JSON for each profile.

| Metric | Baseline | Candidate |
|---|---:|---:|
| TP | 24 | 32 |
| FP | 24 | 18 |
| FN | 40 | 32 |
| TN | 40 | 46 |
| UNKNOWN | 0 | 0 |
| accuracy | 50.00% | 60.94% |
| precision | 50.00% | 64.00% |
| recall | 37.50% | 50.00% |
| f1 | 42.86% | 56.14% |
| fpr | 37.50% | 28.13% |
| fnr | 62.50% | 50.00% |
| coverage | 100.00% | 100.00% |

## Changed classifications

- FN → TP: 8
- FP → TN: 10
- TN → FP: 4

Synthetic lab scenarios only. Re-encoding does not add independent cases.
This measures decisions against scenario labels, not production effectiveness.

Corpus SHA-256: `55ed04da8915c477628a84baeb0aa21ae2e34837ad9ca8addbe5b816df46d475`

Rules SHA-256: `da82a71bbc6474001cdb98cb962e8ab76019591c51086ec27f2d5722a98743b4`
