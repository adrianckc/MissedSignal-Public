# Coverage review guide

MissedSignal tests scoped, scheduled count rules on labeled exports. A reviewer supplies the ATT&CK mapping and the expected label. The engine evaluates the rule without seeing that label. It does not derive a technique from an event name, confirm the mapping or connect to a SIEM.

## Try a small review

Open **Coverage → Manage scope → Open portfolio JSON** and select [starter.json](starter.json). It contains four synthetic targets. In this training set QRadar has a delay, Sentinel passes both controls, Splunk has a mapped rule without tests and generic has no rule. Eight of twenty checks pass. The health score is 40.0 and the fraction of fully passed targets is 1/4.

| What to do | Expected result |
| --- | --- |
| Select the QRadar cell and replay the incident | The 10:05 UTC run precedes searchability. In the next run the five-minute window excludes the events. The ten-minute trial recovers them in replay. |
| Return to Coverage and select Sentinel | The incident matches, the benign case stays below threshold and the supplied alert counts agree. |
| Choose the Splunk target | The rule needs independent positive and negative tests. It contributes no passes and no failed checks. |
| Choose the generic target | The worklist requests a rule mapping or documented scope review. |

To compare all formats, use **Restore demo**. The full exercise intentionally assigns different evidence conditions to different cells. A format's score cannot be used to compare products. Observations from the same fixture encoded for another adapter are not independent incidents.

## Build a local portfolio

1. In the investigation view open an approved, single-subject case with events and execution history. For a group, choose the rule to evaluate in the scope editor. Each test replays one rule.
2. Under **Coverage → Manage scope**, choose **Current investigation**, select the exact technique ID and set a priority. Enter a stable rule ID if the case has none. Select **Incident** when the rule should match at least once, or **Benign** when it should never match. Determine the label independently of the replay.
3. Select **Start local review**. The synthetic portfolio is excluded. Return to the investigation view, load an independent control and add it to the same technique, profile and rule. For a planned control use **Target without rule** or **Rule without tests**.
4. Use **Save portfolio JSON** before reloading. This file contains original unmasked evidence. Keep it on an approved device and outside version control. The current portfolio lives in browser memory, separate from saved investigation history. To revise a mapping or remove a test, edit a local copy and reopen it.

Never combine unrelated subjects or tenants into a replay. Use one reviewed environment per portfolio. ID uniqueness, format checks and exact duplicate detection cannot establish label independence or source provenance.

### Minimal structure

```json
{
  "version": 1,
  "scope": [
    {"technique": "T1110.001", "profiles": ["qradar", "sentinel"], "priority": "P1"}
  ],
  "rules": [
    {"id": "local-auth-rule", "profile": "qradar", "technique": "T1110.001", "tests": []}
  ]
}
```

Each test has a `label` (`incident` or `benign`) and a `case` containing a [MissedSignal input](../../README.md#import-a-new-siem). See the complete [starter file](starter.json). Give each test in a rule its own case ID and event sample. If a case specifies a rule ID, it must match the mapping. Tests for the same rule must share the profile, match logic, threshold, baseline lookback, field mappings, record selection and estimate setting. Trial windows are separate from the scored baseline. Custom formats use the `custom` target and an explicit time mapping.

Each technique appears once in scope, with distinct target profiles. A rule ID maps to one exact technique per profile. You can map multiple rules to one target. Use the app's existing request limit of 4 MB including the wrapper and the combined replay budget of 250,000 event/run pairs. Split large exercises into separately documented scopes.

## Read the evidence

**A target** is one exact Enterprise technique or sub-technique ID paired with an in-scope export profile. A technique linked to several tactics counts once per profile. Sub-techniques do not grant parent coverage. The slash in the matrix means outside scope.

| Check | Passing evidence |
| --- | --- |
| Execution | Every supplied execution has status `ok`. Explicit failure fails this check. Suppressed or unverified runs remain unknown. |
| Telemetry | Attested complete export, explicit visibility mode, in-window evidence, no unresolved required fields or visibility for candidate rows. A confirmed delay can demonstrate an incident miss. A negative control needs a visible event. |
| Incident | At least one incident control exists and each incident case has a modeled match. |
| Benign | At least one benign control exists and none of the benign cases matches. |
| Alert agreement | Reliable replays include a match, every execution has an observed alert count and alert presence agrees with each modeled outcome. This checks presence, not downstream delivery receipts or alert multiplicity. |

For each check, a known failure on any mapped rule takes precedence. All mapped rules have to pass the check to earn one point. Otherwise the check stays unknown. Combining one rule's positive with a different rule's negative cannot produce a pass. Missing rule mappings and untested rules have no passing checks.

- **Detection health** equals 100 × passed checks ÷ (5 × scoped targets), rounded to one decimal. Unknowns are included in the denominator, separately from failures. An entirely unknown assessment displays a dash.
- **All checks passed** is the proportion of scoped targets where all five checks passed. A single known failure marks a target failed. A tested target with unresolved evidence and no known failure is inconclusive.
- **Engineering worklist** sorts P1 before P2 before P3, then failed, inconclusive, untested and unmapped. More failed checks sort first within a group. Remaining ties follow input order. Priority does not change scores.
- **Filters** change the displayed matrix and worklist. Only the profile selector recalculates the headline scope. HTML and PDF always cover the entire submitted portfolio.

These scores are MissedSignal's local review criteria. They do not estimate the probability of a breach, measure complete ATT&CK coverage or establish production rule effectiveness.

## Share a result

Open **Export reports**, choose English or 繁體中文（香港） and download HTML or PDF. HTML supports internal links from gaps to checks and action keys. Direct printing uses the [optional PDF setup](../../README.md#optional-pdf-setup). Coverage reports omit raw case content and original case, event and rule IDs. Platform names, technique IDs, gaps, priorities and counts can still be sensitive.

**Navigator layer JSON** creates a [Navigator 4.5 layer](https://github.com/mitre-attack/attack-navigator/blob/v5.3.2/layers/spec/v4.5/layerformat.md) for all profiles or the profile explicitly chosen in the export panel. Open it in an approved local Navigator installation with the matching Enterprise data. MissedSignal never uploads it. Each technique's score combines its in-scope checks. If even one profile failed, the color flags a failure. Other mixed results show incomplete evidence. If no mapped rule was tested, the color distinguishes untested from entirely unmapped. Read the comment for the per-profile breakdown. Unassessed techniques have no score. The version field uses the ATT&CK major version and metadata includes the exact release.

The optional AI selector receives only counts of primary action codes. It may choose one predefined check in executive or full reports. It cannot modify scores, labels or the worklist. Review the local model host's own logging and routing before enabling it.

## Local API and reproducibility

The base URL is `http://127.0.0.1:8765`. All POST requests require `Content-Type: application/json` and `X-Local-Review: 1`.

| Method and path | Input or result |
| --- | --- |
| GET `/coverage/catalog` | Local techniques, tactics, profiles, action descriptions and MITRE license. |
| GET `/coverage/schema` and GET `/schema` | Portfolio wrapper and case schemas. |
| GET `/coverage/demo` | Full synthetic portfolio. |
| POST `/coverage/check` | Send a portfolio. Receive counts, per-profile results, cell checks, rule and test positions and worklist indices. |
| POST `/coverage/report/html` or `/coverage/report/pdf` | Send an object with `portfolio` and `options`. Options support `language`, `zone`, `audience` and `local_ai` as in the investigation API. Masking is mandatory. |
| POST `/coverage/layer?language=zh-HK&profile=sentinel` | Send a portfolio directly. Omit profile to export all. |

The [offline reference](../../attack_data/enterprise.json) is reduced from the [official Enterprise 20.1 STIX bundle](https://github.com/mitre-attack/attack-stix-data/blob/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/enterprise-attack/enterprise-attack-20.1.json). It retains active IDs, names and tactic memberships. The 706 entries comprise 227 techniques and 479 sub-techniques across 15 tactics. The builder checks the original bundle's SHA-256 before use. It has no downloader. The [license](../../attack_data/LICENSE.txt) and source revision accompany the data.

From the repository root, use `python attack_data/build.py path/to/enterprise-attack-20.1.json --check` with your local copy to verify the reduction. In the development/test environment (`requirements.txt`), run `python -m unittest -v test_assurance` for offline scoring, privacy and export checks and `python smoke.py` for browser interactions. Use `python report_demo.py` to regenerate the synthetic reports and layers in `output/pdf/`.
