"""Evidence-based diagnostics over normalized replay results, independent of the SIEM."""
from collections import Counter, defaultdict
from datetime import datetime

# Priority reflects the kind of evidence, not likelihood or business severity.
PRIORITY = ("recorded", "reproduced", "indicator", "gap", "disputed")
CATALOG = {
    "EXECUTION_FAILED": ("scheduler", "Rule execution failed", "Review scheduler errors for this execution."),
    "SUPPRESSED": ("scheduler", "Execution suppressed", "Verify the suppression window and its owner."),
    "LATE": ("ingest", "Late visibility", "Compare receipt and visibility times. Replay a longer window."),
    "FIELD_GAP": ("parser", "Required fields missing", "Compare exported fields with the parser and active rule version."),
    "CLOCK": ("ingest", "Visibility unresolved", "Obtain searchable timestamps and check clock ordering."),
    "COVERAGE": ("ingest", "Coverage unverified", "Check export warnings, missing pages and retention."),
    "RUN_UNKNOWN": ("scheduler", "Execution status unknown", "Collect execution history for this interval."),
    "COUNT": ("rule", "Count below threshold", "Check the intended event set and count threshold."),
    "NO_ALERT": ("delivery", "Replay match without recorded alert", "Compare actual rule logic, exclusions and alert history."),
    "NO_TICKET": ("ticketing", "Recorded alert without ticket", "Check ticket policy and integration receipts."),
    "ALERT_UNKNOWN": ("delivery", "Alert outcome missing", "Supply observed alert counts before attributing a miss."),
}


def diagnose(c, runs, events):
    findings = []
    for n, run in enumerate(runs, 1):
        status, alerts = run["execution"], run["observed_alerts"]
        predicted = run["prediction"]
        hit = predicted == "MATCH"
        matched = len(run["matched"])
        late = len(run["late"])
        estimated = any(events[k][1] is None for k in run["matched"] + run["late"])
        opposed = []
        if alerts:
            opposed.append(f"{alerts} alert(s) recorded. This cannot establish a missed alert.")
        if run["ticket"] is True and not alerts:
            opposed.append("A ticket exists. Verify its relationship to this run.")

        def add(code, level, fact, refs=(), against=(), limits=()):
            component, title, check = CATALOG[code]
            findings.append(dict(code=code, title=title, component=component,
                                 level="disputed" if against else level,
                                 run=n, start=run["start"], end=run["end"], at=run["at"],
                                 support=fact, event_ids=sorted(refs), against=list(against),
                                 limits=list(limits), check=check))

        if status in ("failed", "suppressed"):
            add("EXECUTION_FAILED" if status == "failed" else "SUPPRESSED",
                "recorded", f"Execution status: {status}.", against=opposed)
        if status == "unknown":
            add("RUN_UNKNOWN", "gap", "No verified execution status.")
        if not c.complete:
            add("COVERAGE", "gap", "Completeness was not attested or the import was partial.")
        if run["missing"]:
            fields = sorted({k for ref in run["missing"] for k in events[ref][3]})
            add("FIELD_GAP", "indicator", "Missing: " + ", ".join(fields), run["missing"],
                limits=["A missing export column does not prove a parser failure."])
        if run["unknown"]:
            add("CLOCK", "gap", "No usable visibility time.", run["unknown"])
        if late:
            limits = []
            if estimated:
                limits.append("Receipt time used as a proxy.")
            if status != "ok":
                limits.append("The execution was not verified successful.")
            if not c.complete or run["missing"] or run["unknown"]:
                limits.append("Incomplete evidence for this window.")
            if matched + late < c.threshold:
                limits.append("Adding all late rows still falls short.")
            if alerts is None:
                limits.append("Alert delivery is unknown.")
            counter = opposed.copy()
            if hit:
                counter.append("Enough rows were visible to match without the late rows.")
            add("LATE", "reproduced" if not limits and predicted == "LATE_ARRIVAL" else "indicator",
                f"{matched} visible + {late} late, threshold {c.threshold}.", run["late"], counter, limits)
        if predicted == "BELOW_THRESHOLD" and matched + late > 0:
            add("COUNT", "indicator", f"{matched} visible, threshold {c.threshold}.",
                run["matched"], opposed, ["A low count may be expected."])
        if hit and alerts == 0:
            add("NO_ALERT", "indicator", "Model met threshold. Reported alerts: 0.",
                run["matched"], limits=["Simulated logic may differ from the production rule."]
                + (["Visibility is estimated."] if estimated else []))
        if hit and alerts is None:
            add("ALERT_UNKNOWN", "gap", "Replay matched, but alert history is unavailable.")
        if alerts and run["ticket"] is False:
            add("NO_TICKET", "recorded", f"{alerts} alert(s), ticket marked absent.",
                limits=["Ticket creation may not have been required."])

    findings.sort(key=lambda f: (PRIORITY.index(f["level"]), f["run"], f["code"]))
    return [dict(rank=i, **f) for i, f in enumerate(findings, 1)]


def validate_trial(c, events, baseline, trial):
    """Compare unique events and repeated hits. Never infer delivery or change a rule."""
    if not trial:
        return {"verdict": "NOT_RUN", "reasons": ["Set trial minutes to compare windows."]}

    def counts(batch):
        return Counter(k for r in batch if r["prediction"] == "MATCH" for k in r["matched"])

    old, new = counts(baseline), counts(trial)
    recovered = sorted(new.keys() - old.keys())
    lost = sorted(old.keys() - new.keys())
    repeated = sorted(k for k in new if new[k] > max(1, old[k]))
    late = {k for r in baseline if r["prediction"] == "LATE_ARRIVAL" for k in r["late"]}
    restored = sorted(late.intersection(recovered))
    reasons = []
    if lost:
        reasons.append("Previously matched events lost.")
    if repeated:
        reasons.append("More repeated event hits. Check deduplication.")
    if not c.complete:
        reasons.append("Export coverage unverified.")
    if any(r["unknown"] or r["missing"] for r in baseline + trial):
        reasons.append("Missing fields or visibility evidence.")
    if any(r["execution"] != "ok" for r in baseline):
        reasons.append("Some executions were not confirmed successful.")
    if any(events[k][1] is None for r in baseline + trial for k in r["matched"] + r["late"]):
        reasons.append("Estimated visibility limits validation.")
    if any(r["observed_alerts"] is None for r in baseline):
        reasons.append("Alert history incomplete.")
    if any((r["observed_alerts"] is not None and
            bool(r["observed_alerts"]) != (r["prediction"] == "MATCH")) or
           r["result"] == "NO_TICKET" for r in baseline):
        reasons.append("Recorded outcomes require separate reconciliation.")
    if late - new.keys():
        reasons.append("Some late events remain unmatched.")
    if lost:
        verdict = "REGRESSION"
    elif reasons:
        verdict = "REVIEW"
    elif restored:
        verdict = "RECOVERED_IN_REPLAY"
    elif recovered:
        verdict = "NEW_MATCHES"
    else:
        verdict = "NO_GAIN"
    return dict(verdict=verdict, reasons=reasons, minutes=c.trial, recovered=restored,
                added=recovered, lost=lost, repeated=repeated,
                unresolved=sorted(late - new.keys()))


def shared_findings(rules):
    """Return witnesses with a common open-left interval, not transitive clusters."""
    groups = defaultdict(list)
    for rule in rules:
        for item in rule["findings"]:
            name = rule["dependencies"].get(item["component"])
            if not name or item["level"] in ("gap", "disputed"):
                continue
            if item["code"] == "LATE" and item["level"] != "reproduced":
                continue
            key = (item["component"], name, item["code"])
            groups[key].append((datetime.fromisoformat(item["start"]),
                                datetime.fromisoformat(item["end"]), rule["id"], item["run"]))
    shared = []
    for (kind, name, code), intervals in sorted(groups.items()):
        active = {}
        seen = set()
        for start, end, rid, run in sorted(intervals):
            active = {k:v for k,v in active.items() if v[0] > start}
            if rid not in active or end > active[rid][0]:
                active[rid] = (end, run)
            key = tuple(sorted(active))
            if len(key) >= 2 and key not in seen:
                seen.add(key)
                shared.append(dict(component=kind, dependency=name, code=code,
                                   start=start.isoformat(), end=min(active.values())[0].isoformat(),
                                   witnesses=[dict(rule=k, run=active[k][1]) for k in key]))
    return shared
