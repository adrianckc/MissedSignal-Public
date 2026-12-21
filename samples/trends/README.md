# Monthly detection review

Open **Trends** in the [local lab](../../README.md#try-the-lab). The built-in review follows six months of synthetic investigations. Select a chart metric and then a month to end the review there. **Latest** returns to the last execution month in the full history. Empty months stay on the axis. Profile selection narrows the evidence, rule queue, delay test and report together. Queue search and priority filters affect only the on-screen list.

## From a report to a case

1. In the November exercise, open **Recurring**. QRadar shows six late cases on six days between September and November. Open any witness and replay it to inspect the scheduled runs. A successful trial is evidence for further testing. The trial cannot verify real alert delivery.
2. Check the Sentinel execution records and Splunk alert history. They expose different failure modes. A repeated diagnostic identifies a line of investigation. Confirm the root cause with the original evidence.
3. In **Latency**, filter to Elastic. The receipt P95 is 9 s while the search P95 rises from 58 s to 104 s. Check the index path and timestamp semantics. No rule adjustment is implied.
4. Select **All profiles**, open **Delay test** and try 14, 15 and 30 seconds. One custom-mapped case has a margin of 14 s. Select **Replay** to verify the actual window. **Apply to review** uses the new setting in the queue and future reports.
5. In **Monthly report**, choose a language and audience. The [English](MissedSignal-v09-trends-en.pdf) and [香港繁體中文](MissedSignal-v09-trends-zh-HK.pdf) examples use HKT. [English HTML](MissedSignal-v09-trends-en.html) and [中文 HTML](MissedSignal-v09-trends-zh-HK.html) work offline without scripts.

## Build a history

Use only evidence approved for this device. Begin with [starter.json](starter.json) for a small training review. **History & policy** also accepts the currently analyzed investigation or an explicitly selected snapshot from this browser. For a multi-rule investigation, choose one rule at a time. Assign the expectation independently of the observed outcome. Adding the first local case replaces the exercise. Subsequent additions must share a scope. **Remove a case** only edits the in-memory review. Save the history before reloading.

Each record contains one raw [case input](../../examples/01%20Late%20arrival.json), a stable rule ID, an expectation and a separate alert-history attestation. The example below supplies one complete, labeled, generic case. It is too small for a monthly baseline. The replay matches with 14 s to spare.

```json
{
  "version": 1,
  "scope": "TRAINING",
  "records": [
    {
      "rule": "LOGIN-1",
      "expected": "alert",
      "alerts_complete": true,
      "case": {
        "case_id": "NOV-1",
        "source": "Synthetic identity feed",
        "profile": "generic",
        "match": {"activity": "flag"},
        "complete": true,
        "rows": [{
          "time": "2026-11-02T10:04:08Z",
          "ingested": "2026-11-02T10:04:17Z",
          "available": "2026-11-02T10:04:46Z",
          "activity": "flag"
        }],
        "runs": [{
          "at": "2026-11-02T10:05:00Z",
          "end": "2026-11-02T10:05:00Z",
          "status": "ok",
          "alerts": 1
        }]
      }
    }
  ]
}
```

- `rule` must match `case.rule_id` when present. A declared `case.scope` must match the review scope. Keep an absent scope or rule ID consistent when labeling a source. Scope events and alerts to the same subject, rule and case before import. Supply the original rule configuration for each case.
- The unit is one rule case, regardless of run count. Each profile and rule pair requires distinct case IDs. Exact copies of the same input rows and execution instants in a group are also rejected, even under another case ID. Reordered or reformatted exports can escape this check. Deduplicate upstream. Multiple rules may count the same incident separately.
- Supported presets are QRadar, Sentinel, Splunk, Elastic, OpenSearch, Wazuh, Chronicle, ArcSight, Graylog, Sumo Logic, generic and explicit custom mappings. Unknown profiles require a time mapping and are grouped under `custom`. Use separate scopes or stable, distinct rule IDs for unrelated feeds. Use explicit searchable timestamps and check the meaning of each source clock.
- Dates use the final execution instant per rule case in UTC or HKT (UTC+8). One case spanning months belongs to its final month. The review uses six consecutive calendar months, including the selected month. The queue covers the current and preceding month. A rule seen only last month prompts a sampling check. The selected month can still be in progress.
- The scope supports 1 to 1,500 observations. The engine applies its combined budget of 250,000 event/run pairs. Keep every request under 4,000,000 bytes including the JSON envelope. Smaller monthly exports make investigation and review easier.

## Outcomes and evidence

| Input | Result |
|---|---|
| `expected` omitted or `unlabeled` | Exclude from outcome rates. Keep timing evidence and diagnostic leads. |
| Any positive recorded alert count | `detected` for an expected alert, `noise` for an expected quiet case, regardless of the replay. |
| Every count is explicitly zero and all checks below pass | `missed` for an expected alert, `quiet` for an expected quiet case. |
| Other labeled cases | `unknown`. Resolve the missing evidence before deciding. |

A zero requires both `alerts_complete: true` and `case.complete: true`. Export warnings override the latter. Each execution needs a known status of `ok` or `failed`, no unresolved qualifying fields or clocks, and an explicit zero. At least one row must fall inside a baseline window. In-window visibility must be explicit and ordered, with estimation off. Suppression and unknown execution status prevent a zero verdict. Quiet controls also require successful runs and a visible row with intact fields. A recorded failure can help explain an expected alert that never arrived.

| Measure | Definition |
|---|---|
| Miss rate | Missed / (detected + missed). Only resolved expected alerts enter the denominator. |
| Detection health | (Detected + verified quiet) / all labeled cases, including unknowns. Unresolved evidence earns no success credit. If no labeled case is resolved, health is unavailable. Coverage uses a separate five-check score. |
| Search and receipt delays | Event time to explicit `available` or `ingested` respectively. Use each in-window row once per rule case. Missing times supply no sample for that clock. Exclude reversed event, receipt or search ordering from both distributions. P50 and P95 use nearest rank. |
| Recurrence | The same profile, rule ID and diagnostic code on at least three distinct calendar days in the final three months, with a witness in the selected month. Multiple findings within a case count once per code. Three cases on one day count as one day. |
| Trial recovery | A missed case with `RECOVERED_IN_REPLAY` under its optional alternative lookback. No recorded outcome is changed. |

Treat a missing value as unavailable. A selected collection of investigations may overrepresent failures. Sample composition, data quality and rule revisions can move the rates. The exercise offers no production prevalence estimate, vendor ranking or failure probability.

## Delay test

Only labeled positive cases with recorded alerts, complete evidence, explicit clocks, successful runs and agreement between baseline predictions and recorded alert presence at every run qualify. For each matching run, sort the visibility times of its qualifying rows. With threshold `k`, the margin is the time from the k-th visible row to execution. At equality the row still qualifies. The case margin is the largest margin across its matching runs.

A uniform additional delay larger than the case margin removes all replay matches. Extra delay cannot create new matches in a fixed window. The preview holds the supplied executions, event times, query windows and rule logic fixed. It cannot model future runs, changes to ingestion semantics or actual alert delivery. The [tests](../../test_trends.py) cross-check the calculation by moving timestamps and rerunning the original engine.

## Review policy

The following illustrative defaults can be changed in **History & policy**, or by including a `policy` object in the JSON history. Choose thresholds appropriate for the data source and review cadence.

| Field | Default | Review condition |
|---|---:|---|
| `min_samples` | 5 | Minimum resolved outcomes for health warnings or explicit search samples for P95 warnings, in each applicable month. |
| `health_floor` | 90 | Health below 90%. |
| `drop_points` | 15 | Health falls by at least 15 percentage points against the immediately preceding month. |
| `latency_seconds` | 120 | Rule search P95 exceeds 120 seconds. The row-level over-budget count is shown separately. |
| `drift_seconds` | 30 | Rule search P95 rises by at least 30 seconds **and** reaches at least 1.5 times last month’s value. |
| `repeat_days` | 3 | Minimum distinct days for a recurring signal. |
| `test_seconds` | 30 | Uniform visibility delay for the replay scenario. Any demonstrated loss prompts review. |

Comparisons are per profile and stable rule ID. The two adjacent months must have enough data and a single observed configuration for change warnings. A change to the predicate, lookback, threshold, export mapping, source selector or estimation setting blocks month-to-month alarms. The snapshot cannot detect an unreported production change. Recurrence still follows the stable rule ID across revisions.

- **P1** covers multiple misses, a miss with a recurring signal, or a miss with a recorded execution failure.
- **P2** covers other misses, unexpected alerts, modeled sensitivity to extra delay, health or latency warnings, and other recurring signals.
- **P3** covers remaining evidence, sample size, configuration, history and follow-up checks. A rule with no current flags remains available under **All rules**.

Within a tier, the queue prefers more misses, recurring signals, unexpected alerts, modeled losses and unresolved outcomes, then uses a report-local alias. These priorities organize investigation work. Business impact and incident severity require a separate assessment.

## Batch and API

From the repository root, run the following commands after [installing the lab](../../README.md#try-the-lab). Output paths must be new. The CLI runs without an AI service.

```sh
python monthly.py --demo --month 2026-11 --zone HKT --delay 30
python monthly.py --history samples/trends/starter.json --profile elastic --fail-on P1
python monthly.py --demo --language zh-HK --zone HKT --out monthly-zh-HK.html
python monthly.py --demo --audience technical --out engineering.pdf
python monthly.py --demo --out counts.json
```

The CLI prints aggregate JSON. Optional `--fail-on P1`, `P2` or `P3` returns exit code 3 when a rule reaches that tier or higher, or the month contains no cases. Missing or invalid inputs and output failures return 1. Argument errors return 2. Direct PDF output uses the [optional renderer](../../README.md#optional-pdf-setup).

Run `python app.py` for the local API. All POST requests require `X-Local-Review: 1` and JSON. Each review recomputes results from the submitted cases.

| Endpoint | Purpose |
|---|---|
| `GET /trends/demo` | Synthetic six-month history. |
| `GET /trends/schema` and `GET /schema` | History envelope and raw case model. The existing run importer also accepts mapped CSV. |
| `GET /trends/catalog` | Fixed English warning labels and checks. |
| `POST /trends/open` | Send the raw UTF-8 JSON history as the request body to validate all replays. Returns the **unmasked** history. All three POST routes reject duplicate keys before evaluation. |
| `POST /trends/review` | Supply `history` with optional `month`, `zone` and `profile`. Returns the six-month series, rule and latency summaries, and original case IDs with zero-based record positions. |
| `POST /trends/report/html` or `/trends/report/pdf` | Supply `history`, optional `month` and `profile` and `options`. Use `{"language":"zh-HK","audience":"full","zone":"HKT","masked":true,"local_ai":false}` for a masked full report. If a top-level zone is also supplied, both zones must agree. |

**Privacy.** The review stays in the current tab. Explicitly saved snapshots live separately in the browser. Only selected case inputs enter a history, without snapshot notes or old findings. History JSON contains raw inputs. Review responses include rule and case identifiers. The monthly report and CLI summary use aliases and aggregate statistics. Dates, counts, profiles and patterns may still be sensitive. Check all files before sharing and keep real exports out of Git.

**Optional AI.** Full and executive reports can opt in to the [local model](../../README.md#local-ai-is-optional). The model receives fixed action keys and counts only. A valid response selects a predefined check in the report language. Missing, invalid or unavailable results leave the deterministic report intact. The local service is responsible for its own logging and network settings.
