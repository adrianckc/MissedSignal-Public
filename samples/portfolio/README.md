# MissedSignal v1.1.0 · Interview kit

[Download the offline ZIP](MissedSignal-v1.1.0-interview.zip) · [English speaking notes](MissedSignal-v1.1.0-interview-en.pdf) · [香港繁體中文講稿](MissedSignal-v1.1.0-interview-zh-HK.pdf) · [Docker guide](../../DEPLOYMENT.md)

Extract the entire archive and open `index.html` in a current desktop browser. Keep `briefs/en.pdf` or `briefs/zh-HK.pdf` handy for a screen share without JavaScript. **Speaking notes** opens a printable page from the extracted kit. The hosted [demo](http://127.0.0.1:8765/demo) offers a PDF download. Both versions use the same synthetic replay data. The offline kit has no import, model or server dependency.

## Opening

> What would you check if a sign-in was recorded, the rule ran successfully, and no alert appeared? I separate the event, receipt and search times. Then I reconstruct the query window, change one condition and compare the result with the original alert record.

> 假設平台收到登入紀錄，條規則又成功執行，但冇出告警，你會由邊度查起？我會先分清楚事件發生、平台接收同實際可搜尋嘅時間，再還原每次查詢時段。每次改一個條件，最後對返原本嘅告警紀錄。

## Three minutes with an interviewer

| Time | Action | Point to explain |
|---|---|---|
| 0:00–0:45 | Choose **Trace the miss**. Switch from QRadar to Sentinel and Splunk. | The field names change. At 10:05, a successful sign-in at 10:01 has been received but is still invisible. At 10:10 it is visible but outside the five-minute window. |
| 0:45–1:30 | Choose **Test a change**. Toggle 10 and 20 minutes. | Ten minutes recovers one modeled hit. Twenty minutes yields two hits on the same event. The repeated hit calls for a deduplication check. |
| 1:30–2:15 | Choose **Find the limit**, then **+121s**. | At +120 seconds the event becomes searchable exactly at 10:10. One extra second loses that match. At 10:15 the ten-minute window excludes the 10:01 event. |
| 2:15–3:00 | Expand **Presenter notes**. Show the zero recorded alerts. | Ask for execution logs, search-visibility evidence, clock checks, benign controls, suppression records and the ticket trail. Agree on rollback criteria before recommending a wider lookback. |

![繁體中文示範顯示額外延遲 121 秒，令十分鐘重播失去唯一命中](delay-zh-HK.png)

面試前先試一次離線開啟。按「繁體中文」，依次揀「追查漏報」、「測試改動」同「找出臨界點」。着重講清楚點解收到事件未必即時搜尋到、點解同一事件會命中兩次、同埋點解重播命中仍要查證告警有冇送達。示範結束可以問面試官，團隊平時點樣決定一項規則改動可以上線。

## Technical follow-up

- **What is calculated?** [The exercise generator](../../showcase.py) converts one synthetic sign-in into twelve export profiles using [the corpus encoder](../../corpus.py). The [replay engine](../../engine.py) evaluates three lookbacks and six delays for each profile. The 216 combinations are variations of one scenario. The [presentation](../../Demo.tsx) selects from those precomputed results. The full workspace can analyze new exports.
- **What assumptions matter?** All three runs succeeded. One successful sign-in suffices. Export coverage is explicitly complete. Event time belongs to `(start, end]`. Search visibility must be at or before actual execution. Never infer an indexing timestamp from receipt without labeling the estimate.
- **How would you demonstrate engineering judgment?** Open **Rules** in the full workspace and compare R2 to R3. R2 triggers on two benign scenarios in twelve encodings. R3 fixes those controls. Check the [benchmark results](../../benchmarks/RESULTS.md) separately. Its 128 labeled cases and 3,072 evaluations belong to a different experiment.
- **What would you avoid claiming?** This project tests export adapters, explicit rules and synthetic controls. It cannot establish native SIEM parity, live alert delivery, vendor rankings or a measured production improvement. Real deployment needs an approved evaluation plan and representative data.
- **What can be shared?** Show the extracted kit or a synthetic PDF. Keep private repository access, workspace snapshots, raw exports, browser history and real investigations out of the screen share.

## Portfolio description

**English** · Built a local detection-engineering lab that replays event visibility against scheduled query windows across twelve export profiles. Added labeled regression tests, bilingual reports, Docker health checks and a portable interview demo using synthetic evidence.

**繁體中文** · 開發本機偵測工程工具，支援十二種匯出設定，重播每次排程查詢時事件嘅可見性。加入已標註案例回歸測試、中英文報告、Docker 健康檢查同離線合成示範。

## Rebuild the kit

Run from the repository root. Use the [PDF environment](../../README.md#optional-pdf-setup) and locked Node dependencies. The application and portable demo use separate bundles. No personal investigation data is needed.

```sh
npm ci --ignore-scripts
npm run build
python report_demo.py
```

Inspect all three pages of each `output/pdf/MissedSignal-v1.1.0-interview-*.pdf` alongside the matching HTML. Copy only those two reviewed synthetic PDFs to `samples/portfolio/`. Chromium versions and fonts can affect pagination. Then rebuild and verify.

```sh
python portfolio.py build
python portfolio.py check
python doctor.py
python -m pip install -r requirements.txt
python -m unittest -q
python rulebook.py check --require-approved
python benchmark.py --check
python smoke.py
```

The builder uses an explicit file list and normalized text. The verifier checks filenames, sizes, regular-file modes and contents against the checkout, including a SHA-256 manifest inside the ZIP. After extraction, `sha256sum -c SHA256SUMS` checks the files on Linux. Use a trusted copy of the repository to establish provenance. The manifest is unsigned. The browser test exercises the ZIP with networking disabled and access to local storage blocked.

## What's new in v1.1.0

The portable kit and bilingual PDF briefs identify v1.1.0; the workspace improves replay context and evidence search without changing analysis. See [UI review evidence](../../docs/UI_REVIEW_CANDIDATE.md).

## What's new in v1.0.2

The portable interview kit and PDF briefs identify v1.0.2; web dependency security maintenance leaves replay and scenario outcomes unchanged. See [dependency security](../../docs/DEPENDENCY_SECURITY.md).

## What's new in v1.0.1

The interview kit and PDF briefs introduced v1.0.1 labels. See [indexed replay](../../docs/INDEXED_REPLAY.md); earlier illustrations and v1.0.0 files remain historical examples.

## What's new in v1.0

| Area | Verification |
|---|---|
| Single-user Docker deployment | [Container definition](../../Dockerfile), read-only runtime, non-root user, host loopback, CJK fonts and separate [opt-in model configuration](../../compose.ollama.yaml) |
| Release checks | [Health probes and local doctor](../../DEPLOYMENT.md#what-to-check), deployment and archive [tests](../../test_release.py), [CI](../../.github/workflows/checks.yml) |
| Portfolio | Standalone English and Hong Kong Traditional Chinese demo, PDF and HTML scripts, and the reproducible replay matrix above |

The repository contains the source and a reviewed offline archive. The checks build locally. They do not publish a container image or change repository visibility.
