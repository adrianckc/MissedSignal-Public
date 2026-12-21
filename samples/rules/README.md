# Rule lifecycle guide

One package represents one detection, one declared log source and one fixed set of test controls. The [training package](training.json) contains three revisions. Its [Git folder](../../rules/authentication) keeps YAML files separate from the schedule, decisions and evidence. The dashboard holds the package in memory in the current tab. Use **Save package** before reloading.

![Changed Sigma fields above the two source files](diff.png)

## Try the review

1. In **Rules**, pick **R2**. The second revision extends the window from five to ten minutes. The exclusion at the old boundary disappears. Each of twelve export profiles now matches two benign cases. Select **Quality checks** to see the failed negative and regression checks.
2. Choose **R3** and inspect **Rule diff**. An explicit approval flag excludes the exercises. Open **Impact**, select a profile, then **Replay**. Confirm replacement of the investigation editor. Choose each revision in the rule list to trace its event buckets. Saving an investigation does not persist the rule package.
3. Go back to **Rules**. Choose R1 as the earlier version. R1 and R3 agree on every label, although the logic and window differ. The comparison selector has no effect on the approval reference.
4. Select R3 again and choose **New revision**. Change the count threshold to 10. Supply an actor and a reason and choose **Test draft**. All 36 incident replays are missed. Edit the draft to test again, or record it and follow the rejection path. Every edit invalidates the preview.
5. Click **Reset to training data** to return to the original workspace. This only replaces the in-memory package. **Open package** accepts the downloaded JSON or the [sample](training.json).

**Restore** copies an earlier approved revision's exact YAML, threshold and window to a new draft. It retains earlier decisions. The active approval changes only after a reviewer approves that draft. **Retire rule** closes a history with no active approval.

### 香港繁體中文操作重點

- **Start rule** 建立新紀錄。先匯入 YAML 及測試案例，再核對日誌來源、回溯分鐘和計數門檻。內置案例只供演練，請勿用它們代表實際環境。
- **Test draft** 只作試算。按 **Record draft** 後，再按 **Submit for review** 送審。審批人名稱須與建立及送審人不同。系統不核實身份，正式審查仍須透過有權限管理的流程完成。
- **Rule reports** 可下載中英文 HTML 或 PDF。**Save package** 及 **Save YAML** 會輸出未遮蔽資料。請先確認檔案存放位置，切勿將真實機構日誌或敏感規則提交至示範倉庫。
- **Open in Coverage** 只接受現行獲批版本及已標註的有效技術編號。選擇前先保存現有評估。即使規則重播全部正確，沒有告警紀錄仍須另外核實送達情況。

## Tests and score

**Rule quality** is a project-specific review checklist. Every passing item earns 10 points. The floor is 90/100 and all six required items must pass. The four documentation checks can contribute at most 40 points. A detection with a missed incident can still score 90 and be blocked.

| Check | Passing condition |
|---|---|
| Purpose | A description beyond a placeholder |
| False positives | At least one named benign explanation beyond a placeholder |
| Technique | At least one technique tag and all detected technique IDs active in the [bundled catalog](../../attack_data/LICENSE.txt) |
| Severity | A recognized Sigma level |
| **Status** | Sigma status is `test` or `stable` |
| **Labels** | Incident and benign examples exist for every declared profile |
| **Evidence** | No unknown outcomes. Supply successful runs, complete scoped exports, relevant rows and explicit visibility. Estimated mode cannot pass. |
| **Positive** | Every incident control triggers at least once |
| **Negative** | No benign control triggers |
| **Regression** | Relative to the last preceding approval, no correct decision is lost and no test adds repeated matching event hits. The first approval has no prior reference. |

The replay window is open at the start and closed at the end. Visibility is checked at execution. Control labels apply to a case, not each individual execution. Reuse of one event in multiple matching runs counts as repeated hits. It does not prove alert duplication. A change in run predictions can leave the case label unchanged. Check the trace for timing and event-level differences. A confirmed delay can establish a missed incident. Missing evidence is never counted as a true negative.

**Approval** requires a submitted draft, passing checks and a different actor label from both author and submitter. Actor strings are case-insensitive for this comparison. An open draft or submitted revision must be resolved before appending another. A rejection leaves the earlier approval in place. The next approval supersedes it. A retired history cannot be extended. Review names and notes are self-declared. A file hash alone cannot authenticate a reviewer, prevent deliberate rewriting or establish chain of custody.

**Coverage** accepts one exact active ATT&CK® technique tag at a time from the current approval. The transfer opens a new portfolio with the whole suite and the selected technique. It carries no alert counts. The training suite therefore passes 48 of 60 coverage checks with 12 unknown delivery results. The 100/100 rule quality score and the 80/100 coverage score have different denominators. Verify the mapping and alert history outside the replay.

## Sigma subset

This lab implements a deliberately bounded subset of the [Sigma 2.1 detection rule specification](https://sigmahq.io/sigma-specification/specification/sigma-rules-specification.html) and [modifier specification](https://sigmahq.io/sigma-specification/specification/sigma-appendix-modifiers.html). It does not translate rules to proprietary queries. The scheduled count and lookback live outside the YAML. See the complete [R3 source](../../rules/authentication/r003.yml).

- Use one UTF-8 document with a title, logsource and detection. Lifecycle packages also require one canonical UUIDv4 shared across revisions. Use a new history for a different detection identity or evidence scope.
- Supply at least one of category, product and service. The declared suite scope must match these fields exactly. A definition is descriptive. No metadata field filters the underlying events.
- Supported optional metadata includes `name`, `description`, `status`, `level`, `author`, `tags`, `falsepositives`, `license`, `date`, `modified`, `references` and `fields`. Use ISO dates. The supported rule status values are separate from approval states.
- Named selection maps combine their fields with AND. Literal lists use OR. Use simple or dotted field names. Supported modifiers are `contains`, `startswith`, `endswith` and a final `all` on lists. The condition supports referenced names, parentheses, `not`, `and` and `or` in that precedence order. Every selection must be referenced.
- String comparisons use Unicode case folding. Decimal integers compare by their string representation. Quote ambiguous YAML scalars such as `'yes'`, `'no'` and leading-zero strings. Missing, empty and unsupported event field types remain unknown when they could change a decision. Negating an unknown preserves uncertainty.
- Unsupported constructs include wildcard or placeholder values, regex, aggregations, list-of-map selections, `1 of`, keyword search, correlations, YAML anchors, aliases, tags and duplicate keys. Unknown metadata is rejected. The YAML reader inspects a bounded [PyYAML representation graph](https://pyyaml.org/wiki/PyYAMLDocumentation) without constructing user-defined objects.
- Limit each YAML file to 32,768 characters and 2,048 tokens. Each rule accepts at most 16 selections, 16 predicates per selection, 32 literals per predicate and 100 condition tokens. See [the parser](../../sigma_rules.py) for the precise grammar.

The investigation API also accepts the YAML text in `sigma_yaml` as an alternative to `match` or legacy `sigma`. Keep `threshold` and `lookback` on the case. Direct investigation does not apply the lifecycle score or validate the declared log source against a suite.

## Supply your own controls

Use **Start rule** with **Import YAML** and **Import suite**. Start from the profile-specific [export suite](export-suite.json) or [portable fixtures](../../rules/authentication/suite.json). Both examples contain synthetic data. Keep the target identity, scope, time range and source fixed for each labeled case. Review the labels independently of the rule.

| Field | Meaning |
|---|---|
| `mode` | `portable` encodes each generic case once per profile. `exports` reads each case exactly once using its supplied profile. |
| `profiles` | Distinct target names from the [supported profile list](../../README.md#clock-defaults) |
| `logsource` | Exact category, product or service keys supplied in Sigma |
| `tests` | Array of objects with `label` equal to `incident` or `benign` and a single scoped `case` |

Cases need `case_id`, `source`, `rows`, `runs` and an explicit completeness decision. Leave out rule logic, thresholds, related rules, trial settings, observed alerts and tickets. IDs and raw event samples must be distinct within each profile. Consistent field mappings are required. A labeled suite can fit a narrow question well and still miss important behavior. Raw-row duplicate checks cannot establish independence or provenance.

For portable controls supply a nonempty rectangular array with timezone-aware ISO `time` and `ingested` at whole-second precision and explicit `available` for verification. Avoid reserved vendor clock names. Use the export mode for real envelopes, local column names, finer timestamps or an explicit custom records path.

| Synthetic export | Failure field | Approved exercise | Searchable time |
|---|---|---|---|
| QRadar events | `auth_result` | `exercise` | `visible` |
| Sentinel positional table | `AuthResult` | `IsTest` | `SearchableAt` |
| Splunk results | `result` | `lab_mode` | `ready` |
| Custom nested array | `auth.state` | `auth.approved` | `clock.seen` |

These illustrative fields are provided by the exercise. They are not vendor defaults. Load the export suite with R3 and a threshold of three. Each profile has an incident and an authorized exercise. Change both Sentinel approval mappings to a missing column. The two Sentinel results become unknown while the other six remain conclusive.

## File workflow and CI

Run these commands from the repository root with the base requirements installed. Use a new, ignored `private/` directory for local outputs. The CLI never overwrites an existing output file or directory.

```sh
mkdir private
python rulebook.py lint rules/authentication/r003.yml
python rulebook.py check --require-approved
python rulebook.py pack rules/authentication --out private/training.json
python rulebook.py unpack private/training.json --out private/review
python rulebook.py check private/review --require-approved
```

The following commands exercise the two-person labels using the synthetic export kit. In practice the actual reviewer checks the change independently.

```sh
python rulebook.py draft --suite samples/rules/export-suite.json --source rules/authentication/r003.yml --lookback 10 --threshold 3 --actor Analyst --note "Exercise all four adapters" --out private/draft.json
python rulebook.py move private/draft.json submit --actor Analyst --note "Ready for replay" --out private/review.json
python rulebook.py move private/review.json approve --actor Reviewer --note "Verified the labeled controls" --out private/approved.json
python rulebook.py check private/approved.json --require-approved
```

For a subsequent change, use `draft --from-package private/approved.json` in place of `draft --suite ...`. To restore, use `--restore 1` instead of source, lookback and threshold. Use `move` with `submit`, `approve`, `reject` or `retire`. Draft and move commands save structurally valid packages including blocked or rejected work. Use `check` as the quality gate. Its exit codes are 0 for pass, 1 for a blocked score or required approval and 2 for invalid inputs or history.

For Git review, use one lowercase folder under `rules/` for each distinct rule UUID. Preserve the training folder. Unpack a reviewed package into a fresh directory and review the delta before including a new source file and updated manifest. Never commit company evidence, local packages, real operational rules or identifying notes to this example repository. Each directory contains a fixed `suite.json`, a `revisions.json` manifest and sequential `r001.yml`, `r002.yml` files. The fingerprint covers normalized YAML text, window, threshold and the canonical JSON digest of the suite.

The [workflow](../../.github/workflows/checks.yml) fetches Git history with [checkout](https://github.com/actions/checkout) and compares the current tree to the PR base or previous push commit. A new branch with an all-zero base has no prior-tree comparison. A missing nonzero base fails the check. Existing suites, earlier revisions and recorded decision prefixes must be preserved. Duplicate rule IDs, missing files, invalid transitions, unsupported YAML and failing approvals stop CI. The head must be approved or retired. An intervening rejected revision stays visible. This is deterministic CI validation with read-only repository access. Branch protection, reviewer authentication, signing and deployment remain external.

## Local API and data boundary

The loopback API uses the same `X-Local-Review: 1` header as investigations. Send UTF-8 JSON and keep each POST below 4 MB including the wrapper. A package supports 20 revisions, 128 labeled inputs, 4,096 total control evaluations and 250,000 event/run pairs across its history. Expansion into a coverage portfolio must fit the request budget.

| Route | Input and result |
|---|---|
| GET `/rules/demo`, GET `/rules/schema` | Training package with results, or the package JSON schema |
| POST `/rules/open` | `text` containing package JSON. Returns a validated package and results. |
| POST `/rules/review` | `package` and optional one-based `baseline` and `candidate`. Defaults to the two most recent revisions. |
| POST `/rules/draft` | `actor`, `note`, either a new `suite` or an existing `package`, plus `settings` containing `source`, `lookback`, `threshold` or a prior approval number in `restore`. |
| POST `/rules/move` | `package`, `actor`, `note`, `action`. Returns a new package with a decision and fresh results. |
| POST `/rules/replay` | Review input plus a zero-based row `index` returned by review. Returns an investigation case. |
| POST `/rules/portfolio` | Review input plus `technique`. Returns the unmasked coverage portfolio for the active approval. |
| POST `/rules/report/html` or `/rules/report/pdf` | Review input plus [report options](../../README.md#development). Only masked output is accepted. |

The API recomputes outcomes and never writes your package to disk. Package JSON, standalone YAML and coverage transfers are unmasked. Reports retain settings, version numbers, platform names, counts and review timestamps. Check them before sharing. Local AI is optional, disabled by default and excluded from validation, scoring, approvals and CI. For full or executive reports only, the opt-in request transmits predefined action keys and counts. A model may select an existing key. The report uses fixed localized wording and remains available if the model is absent.
