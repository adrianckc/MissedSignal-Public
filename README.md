# MissedSignal · v1.1.0

[繁體中文](README.zh-HK.md) · [Technical guide](docs/TECHNICAL.md) · [All eight tools](https://github.com/adrianckc/SOC-Investigation-Portfolio) · [License](LICENSE)

**MissedSignal helps analysts find out why the SIEM did not trigger an alert.**<br>
協助分析員查明 SIEM 為何沒有發出警報。

**Offline simulation · 離線模擬**　IBM QRadar · Microsoft Sentinel · Splunk · Elastic<br>
Synthetic exports only. No live SIEM connection or model is required.

## Why did the 10:05 detection miss the sign-in?

Run `docker compose up --build --wait --wait-timeout 120` in this checkout. Open [MissedSignal](http://127.0.0.1:8765) and select **01 Late arrival**. Open the [interactive demo](http://127.0.0.1:8765/demo) for a self-contained replay. For the eight-tool dashboard, run [ClosureLens](https://github.com/adrianckc/ClosureLens-Public) separately.

EV-01 occurred at 10:01 UTC. It first became visible at 10:08. The 10:05 run could not see it. By 10:10 the event lay outside the five-minute window. Inspect the execution timeline and compare the trial with the recorded runs.

**Expected result**

Two events, three runs, one late run and one trial match. A trial match alone cannot establish that an alert was delivered.

[Run the tests and check both report languages](docs/TECHNICAL.md#verification) · [View the example](examples/01%20Late%20arrival.json)

By [Adrian Choy (@adrianckc)](https://github.com/adrianckc) · [PolyForm Noncommercial 1.0.0](LICENSE) · [Required notice](NOTICE) · [Third-party terms](THIRD_PARTY_NOTICES.md)<br>
For commercial use, contact the author separately. 商業用途請先與作者另議。

---

Trace a missed detection from the monthly trend down to the execution window. Compare SIEM exports, test how much delay a rule can absorb, and review rule changes against labeled controls. The analysis runs locally with AI off.

## SOC investigation workflow

Follow a late event from execution to an independent review and an acknowledged shift in the [ClosureLens dashboard](https://github.com/adrianckc/ClosureLens-Public/blob/main/WORKFLOW.md). Start ClosureLens and open [the workflow](http://127.0.0.1:8766/workflow). In the [eight-tool exercise](https://github.com/adrianckc/ClosureLens-Public/blob/main/EIGHT_TOOLS.md), open **SightImpact** to trace a telemetry gap back to the QRadar rule. Use **QueueTwin → Model recorded alerts** to simulate staffing for the two recorded Splunk alerts. A predicted match cannot create work in this simulation.

To transfer a case from this app, open **SOC workflow · Export this stage** under the replay. Enter the verified tenant and subject, confirm scope, then download the JSON. On the dashboard use **Import cases → Start from a MissedSignal case**, or **Combine three stages and optional analyses** when the other stages already exist. To return, open the dashboard's **Reports → Replay inputs** file with **Open case JSON** here. This works without a model.

**香港繁體中文**　在 [統一調查流程](https://github.com/adrianckc/ClosureLens-Public/blob/main/WORKFLOW.md) 選擇「匯入個案」，可以由偵測重播開始，逐步核實證據、交更及匯出中英文報告。在 LAB-008 可由 SightImpact 追查規則覆蓋缺口，再按已記錄的警報數目試算人手。重播命中只供調查參考。請妥善保管含原始資料的 JSON。

The standalone `POST /workflow/stage` accepts the original case JSON as a `document` string, `tenant`, `subject` and `confirmed: true`. It replays the inputs and emits a `soc-stage/v1` packet. Its checksum is an integrity check only. Keep it private and verify scope independently.

**Why did the 10:05 run miss a sign-in the platform received at 10:03?** Open the [offline interview kit](samples/portfolio/MissedSignal-v1.1.0-interview.zip), extract the whole ZIP and open `index.html`. No server, model or SIEM account is needed. Or open **Interview demo** from the [running workspace](http://127.0.0.1:8765/demo).

![MissedSignal demo showing event time, receipt, search visibility and three query windows](samples/portfolio/dashboard.png)

1. Change **QRadar** to **Sentinel** or **Splunk**. The event becomes searchable at 10:08 in every encoding. The 10:10 query already starts too late to include the sign-in.
2. Try a **10 min** lookback, then **20 min**. One distinct sign-in matches once and then twice. Check deduplication before changing a rule.
3. Choose **Find the limit**. Increase the delay from **+120s** to **+121s**. The ten-minute trial loses its only match. The recorded alert count stays at zero.

| Show the project | Start here |
|---|---|
| Interview | [English speaking notes](samples/portfolio/MissedSignal-v1.1.0-interview-en.pdf) · [香港繁體中文講稿](samples/portfolio/MissedSignal-v1.1.0-interview-zh-HK.pdf) · [Demo and Q&A](samples/portfolio/README.md) |
| Run the lab | [Docker Compose](DEPLOYMENT.md) · [Native Python](#try-the-lab) · [Optional local AI](#local-ai-is-optional) |
| Review the evidence | [Regression benchmark](benchmarks/RESULTS.md) · [Multi-cause investigations](#investigate-multiple-causes) · [Export profiles](#import-a-new-siem) |

面試時可先解壓 [離線示範套件](samples/portfolio/MissedSignal-v1.1.0-interview.zip)，開啟 `index.html`，按 **繁體中文**。示範只使用合成資料。切換匯出格式、調整回溯時段，再比較額外延遲 120 秒同 121 秒嘅結果。兩份三頁講稿都放喺 `briefs/`。

## Optional local MCP and detection-review Skill

**Optional event-driven lab:** [SOC Event Gateway v1.0.0](https://github.com/adrianckc/ClosureLens-Public/blob/soc-events-v1.0.0/soc_events/README.md) accepts signed, fixed synthetic events for the pinned standalone MissedSignal engine via a shared local-only HTTP gateway, with persistent deduplication, bounded queue/retries and human review. It is a separate optional capability, not a live integration or operational approval; existing app/CLI/MCP behavior remains unchanged.

The optional adapter in this v1.1.0 checkout wraps the current engine, supports only fixed synthetic examples by default and never queries a live SIEM or deploys rules. The separate immutable mcp-v1.0.0 release remains pinned to engine v1.0.1; it is not reissued here. [Setup, boundaries, tool contract and repository-scoped Skill](docs/MCP.md). The MCP-only dependency profile is independent of the web app.

## v1.1.0 · Replay workspace usability

The selected execution and baseline/trial distinction stay visible. Search the evidence table by reference or missing field; a keyboard-focusable horizontal table preserves timestamp strings on narrow screens. Modeled matches remain distinct from recorded alerts. The replay engine, evidence semantics, dependency pins and workload caps are unchanged. Fresh bilingual speaking notes and the portable interview kit identify v1.1.0. See [UI review evidence](docs/UI_REVIEW_CANDIDATE.md).

## v1.0.2 · Web dependency security maintenance

The app pins FastAPI 0.135.4 and Starlette 1.11.2 to address the reported Starlette dependency advisories. Evidence replay and existing controls remain unchanged. See [dependency maintenance and verification](docs/DEPENDENCY_SECURITY.md).

## v1.0.1 · Indexed Python replay

Larger replay workloads now use a time-window index; small workloads keep the direct scan. Existing evidence semantics and resource caps are unchanged. No Rust dependency. The portable interview kit and its PDFs are refreshed for v1.1.0; earlier screenshots and sample reports are retained as historical examples. See [implementation, verification and rollback](docs/INDEXED_REPLAY.md).

## Local Docker deployment

```sh
docker compose up --build --wait --wait-timeout 120
docker compose exec -T app python doctor.py --port 8765 --require-ai-off --pdf
```

Open [the local workspace](http://127.0.0.1:8765) or [the three-minute demo](http://127.0.0.1:8765/demo). Stop with `docker compose down`. The default deployment includes Chromium and CJK fonts for English and Traditional Chinese PDF exports. It runs one non-root, read-only application container and publishes only on host loopback.

**Deployment scope** · v1.1.0 targets a trusted, single-user workstation. Keep it off public and shared networks. There is no authentication or tenant isolation. The twelve export profiles cover ten platform presets, generic rows and custom mappings. The lab performs offline replay and makes no live SIEM changes. [Read the deployment, verification and recovery guide](DEPLOYMENT.md) before loading your own exports.

## Detection Failure Intelligence & Preventive Analytics

**Which detections would disappear if events became searchable 30 seconds later?** [Start the lab](#try-the-lab) and open **Trends**. The exercise contains 720 synthetic rule cases across six months and twelve export profiles. Each case contributes one outcome, even if it includes several executions.

![Monthly detection health, case outcomes and rules prioritized for review](samples/trends/dashboard.png)

1. **Explain the denominator.** In November, 63 expected alerts were recorded and 6 were missed. The miss rate is 6 / 69 (8.7%). The 3 unresolved cases stay separate. Health credits 63 detections and 47 verified quiet cases across 120 labeled cases (91.7%).
2. **Follow a repeated failure.** Under **Recurring**, open QRadar. Six cases on six distinct days reproduce late visibility. Expand a source case and choose **Replay**. Compare the event time, searchable time and scheduled window. Returning to Trends preserves the selection.
3. **Find a warning before a miss.** Under **Latency**, choose Elastic. Search P95 rose from 58 s to 104 s, still below the 120 s budget. The rule recorded no missed alerts. Check receipt times and indexing before proposing a change.
4. **Stress-test the timing.** Return to **All profiles** and open **Delay test**. One of 63 eligible detections loses every modeled match at +30 s. Set the delay to 14 s and then 15 s to find the boundary. **Apply to review** updates the review queue and report. Recorded outcomes stay unchanged.

![Offline delay test showing a case with only 14 seconds of timing margin](samples/trends/delay.png)

| SOC engineering monthly review · HKT | A4 PDF | Standalone HTML |
|---|---|---|
| English | [Read the monthly report](samples/trends/MissedSignal-v09-trends-en.pdf) | [Download the report](samples/trends/MissedSignal-v09-trends-en.html) |
| 繁體中文（香港） | [SOC 偵測工程月報](samples/trends/MissedSignal-v09-trends-zh-HK.pdf) | [下載月報](samples/trends/MissedSignal-v09-trends-zh-HK.html) |

在 **Trends** 查看每月漏報、重複線索及規則改善次序。選擇 **Delay test**，調整額外延遲，觀察哪些原本命中的案例會失去所有重播命中。試算固定原有執行時段，實際告警紀錄維持不變。**Monthly report** 可匯出英文或香港繁體中文的管理摘要、技術分析及完整月報。

Use **History & policy** to open the [15-case starter](samples/trends/starter.json), add a reviewed investigation or select a saved snapshot. [See the history format, safeguards, warning thresholds and batch workflow](samples/trends/README.md). Results describe only the supplied sample. Synthetic differences illustrate distinct failure modes and cannot rank vendors. The lab never queries or changes a live SIEM.

```sh
python monthly.py --demo --zone HKT --delay 30
python monthly.py --history samples/trends/starter.json --profile elastic --language zh-HK --out monthly.html
```

## Detection-as-Code & rule lifecycle

**What would stop a noisy rule change from being approved?** [Start the lab](#try-the-lab) and open **Rules**. The synthetic sign-in example replays seven labeled cases in twelve export formats for each of three revisions. All 252 evaluations run through the investigation engine.

![Rule quality, changes across SIEM profiles and revision history](samples/rules/dashboard.png)

| Revision | Decision | Result across 84 replays | Quality |
|---|---|---|---|
| [R1](rules/authentication/r001.yml) | Initial approval | Five minutes, three failures. All controls passed. | 100/100 |
| [R2](rules/authentication/r002.yml) | Rejected | Ten minutes. Two benign scenarios now triggered on all twelve profiles. | 80/100 |
| [R3](rules/authentication/r003.yml) | Approved | Keep ten minutes and exclude explicitly approved exercises. All 36 incident and 48 benign replays passed. | 100/100 |

1. Select **R2** in Version history. Open **Quality checks** and **Rule diff**. In **Impact**, filter to Splunk and replay **S7-3-300**. R1 excludes the oldest event on the five-minute boundary. R2 includes it.
2. Select **R3**. The table compares R2 with R3. The approval check still uses R1, the valid approval before R3. Compare R1 with R3 to see that distinction. The 24 corrected decisions represent two distinct scenarios.
3. Choose **Open in Coverage**. The approved rule passes its labeled controls, yet all twelve targets have unknown alert agreement. No delivery logs were supplied. No live SIEM changes occur.

| Masked change review · HKT | A4 PDF | Standalone HTML |
|---|---|---|
| English | [Read change review](samples/rules/MissedSignal-v08-rules-en.pdf) | [Download report](samples/rules/MissedSignal-v08-rules-en.html) |
| 繁體中文（香港） | [偵測規則變更覆核](samples/rules/MissedSignal-v08-rules-zh-HK.pdf) | [下載互動報告](samples/rules/MissedSignal-v08-rules-zh-HK.html) |

在 **Rules** 選擇 **R2**，就可以重播延長回溯時段後新增的誤報。再看 **R3** 如何修正，並核對當時獲批的基準版本。**Rule reports** 可匯出管理層摘要、技術覆核或完整報告。報告省略規則原文、姓名、備註及事件識別資料。**Save package** 會保留完整未遮蔽資料，請只在獲授權的裝置使用。

For a new rule, open **Start rule**, import a supported Sigma YAML document and a labeled suite, then **Test draft**. Save the package before refreshing. See the [rule workflow, score policy and CLI](samples/rules/README.md), [training package](samples/rules/training.json) and [profile-specific control suite](samples/rules/export-suite.json). The suite and Sigma log source must agree. You are responsible for scoping the exported rows.

```sh
python rulebook.py lint rules/authentication/r003.yml
python rulebook.py check --require-approved
```

GitHub Actions checks the rule history on pushes and pull requests, runs the regression suite and exercises the interface. Decisions in a package use self-declared labels. Verify identity in your Git review process. The workflow has read-only repository permissions and performs no deployment.

## Detection coverage & SOC engineering

**Which mapped rules can you actually verify?** [Start the lab](#try-the-lab) and open **Coverage**. The synthetic exercise scopes eight Enterprise ATT&CK® IDs across twelve export profiles. Of 92 in-scope combinations, 80 have rules, 71 have tests and 48 pass every check. The matrix separates failed tests, insufficient evidence, untested rules and missing mappings.

![Detection coverage matrix, selected QRadar late arrival and prioritized engineering checks](samples/coverage/dashboard.png)

### Three-minute demonstration

1. Pick **T1110.001 × QRadar**. Open the incident replay. The events become searchable at 10:08 UTC, after the first execution. Compare five and ten minutes. Return to **Coverage** to inspect the rest of the portfolio.
2. Choose **T1078.004 × Sentinel**. The positive replay matched, yet the recorded alert count is zero. Check the delivery history separately. Then open **T1098.003 × Splunk** to inspect a benign maintenance example that also matched.
3. Filter by tactic, profile or outcome. Open **Manage scope** and load the [small training portfolio](samples/coverage/starter.json) to try a four-target review. Choose **Restore demo** to return. **Export reports** produces a masked review or an offline Navigator layer.

**How to read the numbers.** The sample passes 300 of 460 checks, giving a health score of 65.2/100. Only 48 of 92 targets pass all five checks (52.2%). Each exact technique and profile pair counts once. Untested targets earn no credit. These are test results for deliberately different synthetic evidence, with no comparison of vendor effectiveness or claim of production coverage.

| Engineering samples | A4 report | Interactive HTML | Navigator 4.5 |
| --- | --- | --- | --- |
| English | [Read PDF](samples/coverage/MissedSignal-v07-coverage-en.pdf) | [Download HTML](samples/coverage/MissedSignal-v07-coverage-en.html) | [Layer JSON](samples/coverage/MissedSignal-v07-layer-en.json) |
| 繁體中文（香港） | [偵測覆蓋報告](samples/coverage/MissedSignal-v07-coverage-zh-HK.pdf) | [互動報告](samples/coverage/MissedSignal-v07-coverage-zh-HK.html) | [矩陣圖層](samples/coverage/MissedSignal-v07-layer-zh-HK.json) |

完整報告分為管理層摘要、跨平台覆蓋矩陣、工程覆核清單及建議行動。按矩陣內的缺口可跳至相應檢查，再按行動編號查看建議。評估範圍由使用者指定。規則對應、測試覆蓋及實際通過是三個不同指標。

See the [coverage guide](samples/coverage/README.md) for your own cases, scoring, privacy, the local API and the [pinned MITRE Enterprise ATT&CK 20.1 data](https://github.com/mitre-attack/attack-stix-data/releases/tag/v20.1). The [MITRE license](attack_data/LICENSE.txt) accompanies the offline catalog.

## Investigation reports · 調查報告

**How would you brief a manager and hand the same evidence to a detection engineer?** In the [synthetic case](examples/15%20Shared%20dependency.json), QRadar and Sentinel reproduce a delay. Splunk has a different problem to investigate. The three-page investigation samples below were generated with v0.6. They separate those observations, list checks for the reviewer and link each finding to a numbered run or event.

| Masked sample · HKT | Printable PDF | Interactive HTML |
| --- | --- | --- |
| English | [Read the report](samples/reports/MissedSignal-v06-en.pdf) | [Download and open locally](samples/reports/MissedSignal-v06-en.html) |
| 繁體中文（香港） | [閱讀調查報告](samples/reports/MissedSignal-v06-zh-HK.pdf) | [下載後在瀏覽器開啟](samples/reports/MissedSignal-v06-zh-HK.html) |

1. [Start the lab](#try-the-lab), choose **15 Shared dependency** and set UTC or HKT in the top bar. Open **Reports** under **Run analysis**.
2. Choose English or 繁體中文（香港）. **Executive summary** lists the evidence categories, top findings and review priorities. **Technical + evidence** covers each rule, conflicting observations, trial limitations, shared windows and event clocks. **Full report** includes both.
3. Keep **Mask identifiers** checked. Choose **Download HTML** for a self-contained file with section links and a compact view. Printing includes the full detail even when compact view is on. Use **Download PDF** for direct A4 output with page numbers.

**Privacy boundary.** Masking replaces case, rule and event identifiers with report-local aliases and omits the input digest. Original timestamps, platform presets, counts and patterns remain visible and may identify an incident. Raw rows, source names, dependency names and saved notes are excluded from both report modes. Internal mode can include original IDs and the technical appendix includes a digest. Review before sharing. Masking does not apply to JSON files or saved history.

中文版可選「管理層摘要」、「技術調查及證據附錄」或完整報告。預設會以代號取代案件、規則及事件編號，但時間、平台及統計數字仍會保留。分享前請先覆核。案件紀錄及 JSON 匯出仍含原始識別資料。

### Optional PDF setup

HTML and browser printing work with the base installation. For direct PDF export, use the same Python environment that runs the app.

```sh
python -m pip install -r requirements-pdf.txt
```

On Windows, the renderer uses installed Microsoft Edge. On Linux or macOS, run `python -m playwright install --only-shell chromium` and ensure [Playwright's browser dependencies](https://playwright.dev/python/docs/browsers) and a Traditional Chinese font such as Noto Sans CJK TC are installed. Restart the app after setup. The renderer prints the generated HTML in a disposable browser context with page networking and JavaScript disabled. If unavailable, download HTML and print it from your browser. Run `python report_demo.py` to generate bilingual monthly, rule, investigation and coverage reports plus Navigator layers under `output/pdf/`.

CI uses Ubuntu 24.04. The [Playwright 1.60 browser registry](https://github.com/microsoft/playwright/blob/v1.60.0/packages/playwright-core/src/server/registry/index.ts#L173-L183) includes its Chromium headless shell. On Ubuntu 26.04 the pinned installer reports an unsupported platform. The HTML export is independent of Playwright.

### Save and compare investigations

**Investigation history** is opt-in. Choose a snapshot name, status and optional notes, then **Save snapshot**. Each save creates a separate record with the unmasked input and analysis. **Load history** lists saved records on this browser profile and origin. Search by case ID, name, status, primary platform, notes or UTC date. **Reopen** replaces the editor and reruns the saved input through the current engine. **Delete** removes the selected local record after confirmation.

Try **01 Late arrival**. Save a baseline, set the trial to 20 minutes, then save a second snapshot. Select the baseline first and the revision second. Compare the primary metrics and trial verdict, then inspect any changes across all rules. In this example, the baseline findings stay the same while the longer trial adds a repeat hit. Finding identity uses rule ID, execution instant and finding code. The comparison also checks evidence references, support, query boundaries, counterevidence and limits. Removal alone cannot establish recovery.

![One event recovered by both trials, with a repeat hit only at twenty minutes](samples/reports/trial-review.png)

**Storage.** IndexedDB stores unmasked snapshots without application-level encryption. Save only approved evidence on a trusted device. Use the same URL, port and browser profile to revisit it. Clearing site data can erase history. No server-side case database, synchronization, multi-user permissions or audit trail is provided. JSON exports are independent of the snapshot store.

## Detection regression lab

**Would a longer window reduce missed sign-ins without adding too much noise?** Compare two versions of a scheduled count rule across 128 labeled scenarios. The example candidate recovers 8 missed incidents and removes 10 false positives, but also creates 4 new false positives and still misses 32 of 64 incident cases. These are synthetic test results, not deployment guidance.

![QRadar format, four new false positives](benchmarks/dashboard.png)

1. [Start the local app](#try-the-lab) and open **Benchmark lab**. Select QRadar, Sentinel, Splunk or any other listed format. Each view uses the same cases.
2. Click **TN → FP**, then **Replay** beside S5-3-300. The oldest failed sign-in lies exactly on the five-minute window's excluded boundary. Choose the second rule to see why ten minutes includes it. Save any unsaved investigation first.
3. Expand **Try another rule**, set the threshold to 9 and run the comparison. The fixture has at most five failures per case. Inspect the failed gates, export the trial JSON and restore the snapshot. No SIEM settings or committed files change.

Run `python benchmark.py --check` to reproduce the [results](benchmarks/RESULTS.md) and verify the dashboard snapshot. The [benchmark guide](benchmarks/README.md) explains labels, metric denominators, custom rules, case format, gates and limitations. Local AI is never called during benchmarking.

![Three synthetic rules with one shared late visibility candidate](diagnostics.png)

## Investigate multiple causes

Start with **15 Shared dependency**. Three simulated rules consume the same identity feed. The QRadar export shows a failed execution and an earlier late arrival. Sentinel independently reproduces the delay. Splunk saw its event in time but has no recorded alert. The graph links all three consumers; the shared delay finding identifies only the first two.

1. Select the failed execution, then **Trace run 3** to inspect the exact window. Select the second finding to inspect the late event ID.
2. Choose **AZ-sign-in** in the graph to compare the Sentinel trial and its timeline. The ten-minute simulation recovers the late event. The QRadar trial still requires review because one execution failed.
3. Open **16 Counterevidence**. The recorded alert challenges a missed-alert explanation even though the replay found a delay. The ticket is marked absent.
4. Open **17 Duplicate risk**. A longer lookback recovers the event but also counts it twice. Compare 10 and 20 minutes in the primary trial control.

### Evidence and ranking

Findings are sorted per rule by evidence category, run number, then stable code. The categories in order are recorded conditions, reproduced delays, indicators, evidence gaps and disputed explanations. Each includes support, event references when available, counterevidence, limitations and a suggested check. This is an inspection order, not a probability or severity score. Missing data cannot establish a collector failure. An absent ticket cannot establish a broken integration.

### Compare your own rules

Open the case editor and use the structure in [example 15](examples/15%20Shared%20dependency.json). Add `rule_id`, `scope` and `dependencies` to the primary case. Each entry in `related_rules` is another complete rule input with the same case ID and explicit scope, a distinct rule ID and its own events, runs and optional trial. Never combine tenants. Scoping is supplied by the reviewer. Replacing events clears the group.

```json
{"case_id":"LAB-015","rule_id":"QR-login","scope":"LAB-A",
 "dependencies":{"ingest":"identity-feed","scheduler":"qradar-jobs"}}
```

The example above is a metadata fragment. Dependency keys are ingest, parser, scheduler, delivery and ticketing. Use identical component names only for verified shared infrastructure. The engine looks for the same finding code on the same declared component in overlapping (start, end] query windows. It reports the first overlap for each distinct active rule set. It excludes gaps, disputed explanations and delays that cannot be reproduced. A shared candidate is a correlation to check, not proof of a common failure. No transitive grouping is performed.

### Remediation validation

Each rule with a trial automatically compares matched event IDs across executions. **REGRESSION** means a previously matched event was lost. **REVIEW** flags repeated hits, inconsistent observations, uncertain inputs, unverified executions or unresolved late events. **RECOVERED_IN_REPLAY** requires recovery of a previously missed late event without these flags. **NEW_MATCHES** alone does not establish recovery. **NO_GAIN** and **NOT_RUN** distinguish an unproductive trial from an omitted one. Repeated hits count event reuse, not confirmed duplicate alerts. The simulation changes only lookback and never writes to a SIEM.

The combined budget is 12 rules and 250,000 event/run pairs per request. Main report fields and metrics refer to the primary rule. `diagnostics.rules` contains findings and validation for every rule. `diagnostics.shared` includes the overlap and witness runs. `related_replays` follows the order of `related_rules`. The schema version stays at 1 for ClosureLens, which reads the primary replay only.

## Cross-SIEM imports

Replay the same synthetic incident across **11 QRadar export**, **12 Sentinel export** and **13 Splunk export**. Each record occurred at 10:01 UTC, was stored or indexed at 10:03, and became searchable at 10:08. Look for a late arrival in run 1 and a match under the ten-minute trial in run 2. **14 OpenSearch partial** deliberately omits a hit. Its import warning overrides the case's claim of complete coverage.

Open **Import audit** for parser format, mapped fields, generated IDs, missing columns and clock coverage. A supplied timestamp is not a guarantee of validity. See `import_audit` in the exported report.

## Interactive replay

![Single-rule replay](preview.png)

Select an execution in **Rule execution timeline**. Inspect any of seven **Detection pipeline** stages to see the evidence for that run. Choose an event ID to trace it across runs. Switch between baseline and trial to see how the same evidence behaves under a different lookback. **Focus window** limits the plot to one execution plus the selected event. All controls work with the keyboard.

The bar shows the query interval, the diamond shows actual execution, and a dashed segment shows any scheduling delay. The gold line tracks event time. The green dashed line marks known searchability. A receipt square alone does not establish visibility. Estimated mode is opt-in. Times are displayed in UTC or Hong Kong time. Use the JSON export for full precision.

| Question | Try this synthetic case |
| --- | --- |
| Can a late execution still see an event? | **08 Sentinel replay** ends the query at 10:05 UTC and executes at 10:10. The 10:01 event became visible at 10:08. |
| How do equivalent records compare? | **09 Elastic replay** and **10 Custom gateway replay** represent the same timing with nested ECS fields and UTC+8 respectively. Compare run 2 under the ten-minute trial. |
| Can an alert exist despite incomplete logs? | **06 No ticket** records an alert while the replay lacks proof of visibility. Inspect Alerts and Ticket separately. |

Reports retain schema version 1 for ClosureLens. Each run adds a modeled `prediction` and seven `stages` alongside the original `result`. A stage's `groups` lists the run arrays holding its event IDs. Recorded alerts may change the baseline finding without changing the modeled prediction. Trial delivery and ticket stages are unmodeled. These are checks on supplied evidence, not live health probes.

## Try the lab

The React build is included. Use Python 3.12+ (tested locally on Windows with Python 3.14). Only dependency installation requires a package registry. On an already prepared Windows machine double-click **Start.cmd**, then open [the local console](http://127.0.0.1:8765). Press Ctrl+C to stop.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-runtime.txt
.\.venv\Scripts\python doctor.py
.\.venv\Scripts\python app.py
```

On Linux replace the interpreter path with `.venv/bin/python`. For the following commands use the interpreter with the requirements installed.

```sh
python app.py "examples/01 Late arrival.json"
python -m pip install -r requirements.txt
python -m unittest -v
```

The CLI writes a JSON report to stdout. Unsaved edits reset on refresh or scenario change. Save a **case** for replay and **findings** for review, or explicitly save a local snapshot. The digest covers the sorted, JSON-serialized input, not the original export bytes or chain of custody.

## Five-minute walkthrough

1. Open **Late arrival**. EV-01 occurs at 10:01 UTC. Its first confirmed visibility is 10:08. The 10:05 run cannot see it. At 10:10 the five-minute lookback excludes it.
2. Compare the ten-minute trial with a twenty-minute trial. With twenty minutes, two matching executions count the same event. Repeated hits are a reason to examine deduplication, not proof of duplicate alerts.
3. Open **QRadar visibility**. The export includes storage time but no searchability evidence. Expand **Map export columns**, enable estimates and apply. Compare the hypothesis with the initial inconclusive result.
4. Return to **Late arrival**, export the findings, then attach them to ClosureLens case LAB-001. A late run by itself never proves a data gap.

## Import a new SIEM

1. Start with a matching sample and select the SIEM profile. **Replace events** accepts UTF-8 CSV, JSON, JSONL or a supported JSON envelope. Changing the profile alone does not convert data. Replacing events clears prior runs and run mappings, resets the case identity, and disables coverage and visibility assumptions.
2. **Load runs** imports execution history separately. Until runs are supplied, the editor prompts for them and analysis is unavailable. Use **Map export columns** to map headers, adjust the rule and set the table or nested array path. Review inherited mappings and thresholds before accepting results.
3. Check the case ID, source, subject scope, rule and schedule in the JSON editor. The form supports one equality condition. Use JSON for multiple fields. Confirm completeness only after verifying the entire export, all pages and all trial windows.

### Supported export structures

| Profile | Format and safeguards |
|---|---|
| [QRadar](https://www.ibm.com/docs/en/qradar-on-cloud?topic=language-event-flow-simarc-fields-aql-queries) | Ariel `events[]`, flat CSV or JSON. Recognizes case variants of deviceTime, startTime, endTime and eventCount. Conflicting aliases or an eventCount other than 1 stop replay. |
| [Sentinel / Log Analytics](https://learn.microsoft.com/en-us/azure/azure-monitor/logs/api/response-format) | `tables[].columns[].name` with positional rows. Specify `table_name` for multiple tables. Both ingestion_time and ingestion_time() are recognized. PartialError makes coverage unverified. |
| [Splunk](https://help.splunk.com/en/splunk-enterprise/rest-api-reference/10.6/search-endpoints/search-endpoint-descriptions) | Final results arrays, JSONL result objects, fields + rows, fields + columns. Preview chunks are rejected. Search messages and nonzero initial offsets prevent full coverage. |
| [Elastic](https://www.elastic.co/docs/solutions/search/the-search-api), [OpenSearch](https://docs.opensearch.org/latest/search-plugins/searching-data/retrieve-specific-fields/), Wazuh indexer | `hits.hits[]._source` plus index/document ID fallback. Inexact, missing or mismatched hit totals, failed shards and timeouts limit coverage. |
| Graylog / Sumo Logic | `messages[].message` or `messages[].map` respectively. Confirm which endpoint produced the file. |
| Chronicle, ArcSight, generic and custom | Flat or nested records, or a JSON envelope with an explicit `records_path` such as `data.items`. Custom paths bypass platform-specific envelope checks. Verify completeness manually. |

The examples are synthetic fixtures with an explicit `available` field added to represent independent searchability evidence. Real exports may lack it. Leave estimates off unless a labeled proxy is appropriate. Parsing a file does not validate its provenance, identify every form of truncation or run the vendor's query engine.

### Execution history

Use an array of run objects, or a string containing CSV, JSON or JSONL in `runs`. Dates must have an offset. Omitted status defaults to unknown. Normalize source status values to ok, failed, suppressed or unknown. Blank optional CSV values represent missing evidence.

```csv
executed,windowEnd,status,alerts,ticket
2026-12-01T10:05:00Z,2026-12-01T10:05:00Z,ok,0,
2026-12-01T10:10:00Z,2026-12-01T10:10:00Z,ok,1,true
```

For this file set `"run_mapping":{"at":"executed","end":"windowEnd"}`. Avoid substituting an alert timestamp for the actual execution time. Use distinct columns for each clock when available.

### Clock defaults

|Profile|Event time default|Optional ingest or receipt proxy|
|---|---|---|
|generic|time|ingested|
|qradar|deviceTime|endTime|
|sentinel|TimeGenerated|ingestion_time|
|splunk|_time|_indextime|
|elastic / opensearch|@timestamp|event.ingested|
|wazuh|timestamp|ingested|
|chronicle|metadata.eventTimestamp|metadata.ingestedTimestamp|
|arcsight|endTime|managerReceiptTime|
|graylog|timestamp|gl2_receive_timestamp|
|sumo|_messagetime|_receipttime|

These are editable column presets for exports, not native connections or full vendor rule emulators. Verify fields against the actual export. Use **custom** with an explicit mapping for any other source. QRadar deviceTime is log source time, startTime is distinct, and endTime is storage time. Override time when your rule uses a different clock. Provide one record per distinct event, with multi-record aggregations expanded beforehand.

```json
{
  "case_id":"LOCAL-1","source":"custom sign-ins","profile":"custom",
  "mapping":{"time":"logged","available":"visible","id":"ref","action":"auth.result"},
  "rows":[{"ref":"E1","logged":"2026-12-01T10:01:00Z","visible":"2026-12-01T10:08:00Z","auth":{"result":"success"}}],
  "match":{"action":"success"},"lookback":5,"threshold":1,"trial":10,"complete":true,
  "runs":[{"at":"2026-12-01T10:05:00Z","end":"2026-12-01T10:05:00Z","status":"ok","alerts":0}]
}
```

- Use case-sensitive column names, either literal or dotted paths. Supply stable IDs. Missing IDs use row numbers. Epoch seconds, modern epoch milliseconds and ISO 8601 with offset are accepted for events. Use ISO 8601 with offset for executions.
- Each run has actual execution time `at`, query window end `end`, status (ok, unknown, failed, suppressed), optional alert count and optional ticket presence. Enter real query boundaries, including platform delays. No fixed delay is added. Scope all rows and alert counts to one subject, rule version and data source.
- Each count uses (end − lookback, end] and visibility at or before execution. Lookback and trial are minutes. `complete` is an analyst attestation of full coverage for all windows. `estimate` allows ingest/receipt as an approximation. Unknown visibility, clock inversion and missing fields limit inference. The timeline lists missing keys. An observed alert count can override the baseline label. Trial results ignore observed delivery and retain recorded execution status.
- Use one rule source. `match` uses case-sensitive string equality and AND across fields. The original `"sigma":{"detection":{"selection":{"EventID":4625},"condition":"selection"}}` accepts one case-insensitive literal JSON selection. Supply the text of a [supported YAML rule](samples/rules/README.md#sigma-subset) in `sigma_yaml` for named selections, lists, common modifiers and boolean conditions. The log source does not filter rows. There are no vendor queries, wildcards, joins or correlation. The replay cap is 250,000 event/run pairs.
- A modeled match does not establish causation. Review all runs and source evidence. No rule or ticket is changed.

References: [IBM AQL fields](https://www.ibm.com/docs/en/qradar-on-cloud?topic=language-event-flow-simarc-fields-aql-queries), [Sentinel scheduling](https://learn.microsoft.com/en-us/azure/sentinel/scheduled-rules-overview), [ECS events](https://www.elastic.co/docs/reference/ecs/ecs-event).

## Local AI is optional

With no model configured, both the CLI and dashboard operate without an AI service. To enable the optional investigation summary, first start an existing local [Ollama](https://docs.ollama.com/api/openai-chat-completions) service with an installed chat model, then run in a new PowerShell session:

```powershell
$env:SOC_LOCAL_MODEL = 'qwen3:1.7b'
$env:SOC_LOCAL_PORT = '11434'
python app.py
```

For another local service change the model and port. It must accept unauthenticated non-streaming POST requests at `http://127.0.0.1:PORT/v1/chat/completions`. Use a locally hosted model and verify the service's own routing and logging. An explicit request sends only fixed vocabulary, counts and outcome codes. No raw evidence or identifiers are included. Clear the environment variables and restart to disable.

The optional report priority is off by default, even with a configured model. It is available for full and executive reports only. The model can select an existing finding key for an investigation or an existing action key for a monthly, coverage or rule review. MissedSignal prints the corresponding predefined check in the report language. No model prose is inserted. If the model is unavailable or the key is invalid, the export still completes without an AI priority. Scores, worklist order and verdicts stay unchanged.

## Development

- `trend_evidence.py` derives outcomes, clocks and timing margins from the replay engine. `trends.py` groups evidence by calendar period, profile and rule. `monthly.py` runs local batch reviews. The [Trends guide](samples/trends/README.md) covers the API, evidence constraints and sample calculations.

- `sigma_rules.py` compiles the supported subset. `rule_checks.py` evaluates controls and scores. `lifecycle.py` enforces review transitions. `rulebook.py` runs the file and Git checks. The [rule workflow guide](samples/rules/README.md) describes the stateless API.

- The dashboard calls POST /summary on demand. The engine writes the counts. The model may select a check only by returning a finding key present in this case. Invalid selections are discarded. The older POST /explain endpoint returns unverified free-text questions and is separate from the summary.
- `engine.py` contains the replay model. `diagnostics.py` ranks evidence, checks trial regressions and correlates dependencies. `app.py` exposes CLI and loopback API. `Diagnostics.tsx` renders linked rule investigations.
- GET /schema returns the case schema. POST /analyze accepts a case JSON object. Include the header `X-Local-Review: 1` on POST requests and keep the entire request under 4 MB. Keep this single-user lab on loopback. The request guard does not authenticate callers.
- `showcase.py` replays the interview fixture. `Demo.tsx` presents the results without loading the investigation workspace. `python portfolio.py check` compares the portable kit to the checked-in assets and the engine. [Rebuild the release materials](samples/portfolio/README.md#rebuild-the-kit) after changing them.
- POST /reports/html or /reports/pdf accepts a JSON object containing `case` and `options`. Supply the same input as /analyze in `case`. An empty options object defaults to `{"language":"en","audience":"full","zone":"UTC","masked":true,"local_ai":false}`. Other choices include `zh-HK`, `executive`, `technical` and `HKT`. The server recomputes the analysis. The `X-Report-AI` response header reports `off`, `included`, `no-selection` or `unavailable`. Missing PDF rendering support returns HTTP 503.
- To rebuild React use `npm ci --ignore-scripts` then `npm run build`. With the PDF dependencies installed, run `python smoke.py` to check downloads, history, comparisons, mobile layout, replay and benchmarks. Use `--refresh-previews` only to regenerate README screenshots.
- Keep real case files and reports outside version control. Only synthetic examples belong in the repository. Review each file before publication.
