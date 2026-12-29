# Reproducing the detection benchmark

Run from the repository root with the application requirements installed. The CLI and quality gates do not start a server, contact a SIEM or invoke a model.

```sh
python benchmark.py --check
python -m pip install -r requirements.txt
python -m unittest -v
```

[Generated results](RESULTS.md) · [Machine-readable report](../static/benchmark.json) · [Rules](rules.json) · [Policy](gates.json) · [Scenario definitions](stories.json)

## Experimental design

The question is whether the candidate would produce a match for each labeled investigation in the available replay horizon. The subject is a single synthetic identity per case. The baseline requires three failures in five minutes. The candidate requires three failures in ten minutes and excludes authorized tests. These two simultaneous changes can offset one another. Use the interactive controls to change one factor at a time.

The fixture generator in [corpus.py](../corpus.py) crosses eight stories with four failure counts (2–5) and four ages for the oldest failure (60, 300, 420, 600 seconds). The fixed query ends at 10:15 UTC on 1 December 2026. All other failures are within the last minute. A successful sign-in is present as a distractor. Some stories delay the last one or two failures until after execution. S1-3-300 means story 1, three attempts, oldest age 300 seconds. The interval excludes its left boundary.

Labels reflect the authored stories. Four stories require investigation and four represent benign activity. The engine receives the same unlabeled evidence for both rule versions. Story text and labels are withheld. The stored authorized-test field is a simulated policy input. Its reliability is assumed in this lab. The cases share templates and are **not** independent observations of real users. The 50/50 label mix is artificial. No statistical generalization, production accuracy, or independently held-out validation is claimed.

Each of the 128 cases is re-encoded as generic, QRadar, Sentinel, Splunk, Elastic, OpenSearch, Wazuh, Chronicle, ArcSight, Graylog, Sumo or custom input. The 3,072 evaluations are 128 cases × 12 encodings × 2 rules. Profiles cover export shapes and timestamp aliases. The suite does not execute native AQL, KQL or SPL. CI compares predictions and the event IDs in the matched, late, unknown, missing and other groups across formats. Duplicating observations across encodings never increases the sample count in a profile's metrics.

## Scoring

A case is positive if any successful modeled execution matches. With no match, a failed, suppressed, unknown or insufficiently evidenced execution yields UNKNOWN. Otherwise the result is negative, including late arrivals that never match. Observed alerts are not the truth label. This evaluates case-level detection within the supplied horizon, not the correctness of root-cause ranking, real delivery, or the number of duplicate alerts.

| Quantity | Calculation |
|---|---|
| TP / FN | Incident label with / without a match among conclusive cases |
| FP / TN | Benign label with / without a match among conclusive cases |
| Accuracy | (TP + TN) / (TP + FP + FN + TN) |
| Precision | TP / (TP + FP) |
| Recall | TP / (TP + FN) |
| F1 | 2TP / (2TP + FP + FN) |
| FPR / FNR | FP / (FP + TN) and FN / (FN + TP) |
| Coverage | Conclusive cases / all cases |

Undefined ratios are null in JSON. Unknowns are counted separately. The dashboard shows raw counts alongside percentages. Transition counts pair the same scenario across versions, so improved aggregate scores cannot hide a newly missed case.

## Quality gates and review

The committed policy is a regression budget for this demonstration, not an enterprise acceptance threshold. Each profile must have at least 128 cases, no unknowns in either version, no newly missed TP (including TP to UNKNOWN), no net increase in false positives, no more than four new false positives and candidate recall and precision of at least 0.50. Undefined recall or precision fails. Four is the known gross false-positive cost of this example. Review it before considering any production change.

CI runs unit tests, then `python benchmark.py --check`. That command also compares the deterministic Markdown and JSON to their committed snapshots, including input and rule digests. Exit 0 means the requested checks passed. Exit 1 indicates gate or snapshot failure. Exit 2 indicates invalid input or a file error. The JSON result contains per-profile metrics and individual decisions. CI writes a human-readable job summary on success. Reports omit volatile wall-clock durations to keep reproduction stable.

After an intentional fixture or rule change, review the scenario-level diff first. Run `python benchmark.py --refresh` only for the built-in suite. It refuses to update failed results. Review both resulting files and rerun the checks. Never refresh merely to make a failure disappear. The dashboard reads that generated snapshot locally. Ad hoc trials use the same engine and budget in memory without changing the snapshot.

## Evaluate local rules and cases

Copy [rules.json](rules.json) under the ignored private directory and edit the two names, literal match fields, thresholds and windows. Use distinct names. All match conditions are ANDed. Only those rule parameters are varied. The execution history and coverage metadata are held constant. Comparing a different schedule, sequence logic or an aggregation over multiple users requires a different experiment.

```sh
python benchmark.py --rules private/rules.json --out private/experiment.json
python benchmark.py --cases private/cases.json --rules private/rules.json --gates private/gates.json --out private/local.json
```

Use a JSON array for local cases. Each object contains a unique id, an optional story, an incident or benign label and a standard single-rule case. Supply a full case object as in the following example. For real evaluations choose a suitable reviewed policy based on [gates.json](gates.json). A one-case smoke test intentionally cannot satisfy the built-in budget.

```json
[
  {
    "id":"LOCAL-01",
    "story":"Approved exercise",
    "label":"benign",
    "case":{
      "case_id":"LOCAL-01",
      "source":"Synthetic authentication",
      "complete":true,
      "rows":[{"id":"A","time":"2026-12-01T10:01:00Z","available":"2026-12-01T10:03:00Z","outcome":"failure","authorized_test":"yes"}],
      "runs":[{"at":"2026-12-01T10:05:00Z","end":"2026-12-01T10:05:00Z","status":"ok"}]
    }
  }
]
```

The CLI replaces existing match, Sigma selection, threshold, lookback and trial fields with the comparison versions. Leave estimation off for evidence-based comparisons. Native local records are evaluated as supplied, with one combined score and no automatic cross-profile parity assertion. Use separate invocations for isolated tenant or source metrics. The output file must be new. A failed evaluation still writes the requested diagnostic report. Keep private IDs, stories, rule material and reports outside version control. The dashboard never uploads local CLI cases.
