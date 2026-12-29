# MissedSignal MCP result contract

Every review result includes `tool`, `adapter_release`, `engine_release`,
`schema_version`, `case_id`, `input_kind`, `human_review_required`,
`operational_approval_granted`, a data boundary and `result`.

- `replay_summary`: per-rule `metrics`, `lookback`, `threshold`, `mode`,
  `import_audit`, `comparison`. Complete is an importer attestation, not
  independently verified source completeness. `comparison.matches` is
  modeled hits; `unique_events` counts distinct IDs, `repeat_event_hits`
  counts repeat hits.
- `compare_recorded_modeled`: `recorded_runs` has actual supplied
  `observed_alerts`, `ticket` and `execution`; `prediction` remains modeled.
  Trial simulations intentionally have `observed_alerts=null` and
  `ticket=null`, not zero/false. `result` may reflect recorded alert/ticket
  even when modeled prediction differs.
- `review_diagnostics`: rule findings retain exact codes, support, against
  (counterevidence), limits, check, rank and IDs; shared dependencies are
  indicators requiring validation. Trial verdict is simulated only.
- `inspect_evidence_timing`: `timeline.time` = event time;
  `available` = searchable time; `ingested` = receipt clock, not search
  visibility unless explicit estimation mode is chosen. Unknown/reversed
  timestamps stay unknown. Window membership is open-left and closed-right:
  `start < event.time <= end`. Modeled eligibility also requires visibility
  at or before execution `at`.
- Buckets: matched, late, unknown, missing, other. Preserve input evidence
  IDs; missing fields do not prove a parser failure. Do not infer source
  completeness, actual delivery or log loss from these counts.
- Output limit errors are explicit; don't silently truncate or replace IDs.

See engine.py and diagnostics.py for the original deterministic behavior.
