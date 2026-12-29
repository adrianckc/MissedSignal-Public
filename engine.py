"""Evidence-bounded replay of one scoped, scheduled count rule."""
from bisect import bisect_right
from collections import Counter
from adapters import read_export, read_runs
from diagnostics import diagnose, shared_findings, validate_trial
from datetime import datetime, timezone, timedelta
from typing import Literal, Any
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, PrivateAttr, ValidationInfo, model_validator
from sigma_rules import Program, compile_rule

NAME = "MissedSignal"
RELEASE = "1.1.0"
PORT = 8765
PROFILES = {
    "generic": ("time", "ingested"),
    "qradar": ("deviceTime", "endTime"),
    "sentinel": ("TimeGenerated", "ingestion_time"),
    "splunk": ("_time", "_indextime"),
    "elastic": ("@timestamp", "event.ingested"),
    "opensearch": ("@timestamp", "event.ingested"),
    "wazuh": ("timestamp", "ingested"),
    "chronicle": ("metadata.eventTimestamp", "metadata.ingestedTimestamp"),
    "arcsight": ("endTime", "managerReceiptTime"),
    "graylog": ("timestamp", "gl2_receive_timestamp"),
    "sumo": ("_messagetime", "_receipttime")
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Run(Strict):
    at: AwareDatetime
    end: AwareDatetime
    status: Literal["ok", "failed", "suppressed", "unknown"] = "unknown"
    alerts: int | None = Field(None, ge=0, strict=True)
    ticket: bool | None = Field(None, strict=True)

    @model_validator(mode="after")
    def order(self):
        if self.end > self.at:
            raise ValueError("Window end cannot follow execution")
        return self


class Rule(Strict):
    case_id: str = Field(min_length=1, max_length=100)
    rule_id: str | None = Field(None, min_length=1, max_length=100)
    scope: str | None = Field(None, min_length=1, max_length=100)
    dependencies: dict[Literal["scheduler","ingest","parser","delivery","ticketing"], str] = {}
    source: str = Field(min_length=1)
    profile: str = "generic"
    mapping: dict[str, str] = {}
    rows: list[dict[str, Any]] | dict[str, Any] | str
    records_path: str | None = None
    table_name: str | None = None
    match: dict[str, str] = {}
    sigma: dict | None = None
    sigma_yaml: str | None = Field(None, max_length=32768)
    _program: Program | None = PrivateAttr(None)
    threshold: int = Field(1, ge=1, strict=True)
    lookback: int = Field(5, ge=1, le=10080, strict=True)
    runs: list[Run] = Field(min_length=1, max_length=500)
    complete: bool = Field(False, strict=True)
    estimate: bool = Field(False, strict=True)
    trial: int | None = Field(None, ge=1, le=10080, strict=True)
    run_mapping: dict[str, str] = {}

    @model_validator(mode="before")
    @classmethod
    def history(cls, data):
        if isinstance(data, dict) and (isinstance(data.get("runs"), str) or data.get("run_mapping")):
            return {**data, "runs":read_runs(data.get("runs"), data.get("run_mapping", {}))}
        return data

    @model_validator(mode="after")
    def rule(self, info: ValidationInfo):
        for label in [self.rule_id, self.scope, *self.dependencies.values()]:
            if label is not None and (not label.strip() or label != label.strip() or len(label) > 100):
                raise ValueError("Use trimmed, nonempty identifiers up to 100 characters")
        if self.table_name and self.records_path:
            raise ValueError("Use either table_name or records_path")
        if self.sigma_yaml is not None:
            if self.match or self.sigma is not None:
                raise ValueError("Supply exactly one of match, sigma or sigma_yaml")
            # A lifecycle evaluation scopes compiled predicates to this one request.
            cache = (info.context or {}).get("programs", {})
            if self.sigma_yaml not in cache:
                cache[self.sigma_yaml] = compile_rule(self.sigma_yaml)
            self._program = cache[self.sigma_yaml]
        if self.sigma is not None:
            if self.match or set(self.sigma) - {"title", "id", "description", "logsource", "detection"}:
                raise ValueError("Use one rule only. Unsupported Sigma keys")
            det = self.sigma.get("detection")
            if (not isinstance(det, dict) or set(det) != {"selection", "condition"}
                    or det["condition"] != "selection" or not isinstance(det["selection"], dict)):
                raise ValueError("Only a single Sigma selection is supported")
            for k, v in det["selection"].items():
                if ("|" in k or type(v) not in (int, str)
                        or any(ch in str(v) for ch in ("*", "?", chr(92), "%"))):
                    raise ValueError("Only literal strings or integers in Sigma subset")
                self.match[k] = str(v)
        if self._program is None and (not self.match or not all(k and v for k, v in self.match.items())):
            raise ValueError("Supply a nonempty match, literal Sigma selection or sigma_yaml")
        if any(b.at <= a.at for a, b in zip(self.runs, self.runs[1:])):
            raise ValueError("Order executions by strictly increasing time")
        if any(r.ticket is True and r.alerts == 0 for r in self.runs):
            raise ValueError("Contradictory ticket and alert counts")
        return self


class Case(Rule):
    related_rules: list[Rule] = Field(default_factory=list, max_length=11)

    @model_validator(mode="after")
    def group(self):
        if self.related_rules:
            rules = [self, *self.related_rules]
            if not self.scope or any(r.case_id != self.case_id or r.scope != self.scope for r in rules):
                raise ValueError("All related rules require the same explicit scope and case_id")
            ids = {r.rule_id for r in rules}
            if None in ids or len(ids) != len(rules):
                raise ValueError("Each related rule and the primary rule need a unique rule_id")
        return self


def field(row, key):
    if key in row:
        return row[key]
    obj = row
    for part in key.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def instant(value):
    if value in ("", None):
        return None
    if isinstance(value, bool):
        raise ValueError("Invalid timestamp")
    try:
        stamp = float(value)
    except (TypeError, ValueError):
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("Use timezone-aware timestamps")
        return dt.astimezone(timezone.utc)
    return datetime.fromtimestamp(stamp / 1000 if abs(stamp) >= 1e11 else stamp, timezone.utc)


def normalize(c):
    keys = PROFILES.get(c.profile.lower())
    if not keys and not c.mapping.get("time"):
        raise ValueError("Unknown profile requires mapping.time")
    time, ingest = keys or PROFILES["generic"]
    mapping = {"time": time, "ingested": ingest, "available": "available", "id": "id", **c.mapping}
    profile = c.profile.lower()
    batch = read_export(c.rows, profile, c.records_path, c.table_name)
    # Alias expansion must never alter nested objects in the submitted evidence.
    rows = [dict(row) for row in batch.rows]
    if profile == "qradar":
        for row in rows:
            for key in ("deviceTime", "endTime", "startTime", "eventCount"):
                aliases = [v for k,v in row.items() if k.casefold() == key.casefold()]
                if aliases:
                    if any(v != aliases[0] for v in aliases[1:]):
                        raise ValueError(f"Conflicting QRadar aliases for {key}")
                    row[key] = aliases[0]
            if str(row.get("eventCount", 1)) != "1":
                raise ValueError("QRadar aggregated eventCount cannot establish individual times. "
                                 "Export unaggregated events.")
    if profile == "sentinel" and "ingested" not in c.mapping:
        for row in rows:
            if "ingestion_time()" in row:
                row.setdefault("ingestion_time", row["ingestion_time()"])
    if len(rows) * len(c.runs) > 250000:
        raise ValueError("Limit replay to 250,000 event/run pairs")
    events = {}
    seen = Counter()
    program = c._program
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or None in row:
            raise ValueError(f"Malformed row {i}")
        def get(k):
            return field(row, mapping.get(k, k))
        identity = get("id")
        ref = str(identity) if identity not in (None, "") else f"row-{i}"
        if ref in events:
            raise ValueError(f"Duplicate event ID at row {i}")
        t = instant(get("time"))
        if not t:
            raise ValueError(f"Missing event time at row {i}. Check mapping.time")
        if program:
            other, missing = program.classify(get)
        else:
            values = {k: get(k) for k in c.match}
            missing = [k for k, v in values.items() if v is None or v == ""]
            def equal(v, expected):
                return str(v).casefold() == expected.casefold() if c.sigma else str(v) == expected
            other = any(not equal(v, c.match[k]) for k, v in values.items() if k not in missing)
        visible, receipt = instant(get("available")), instant(get("ingested"))
        seen["available"] += int(visible is not None)
        seen["ingested"] += int(receipt is not None)
        seen["generated_ids"] += int(identity in (None, ""))
        seen["missing_fields"] += int(bool(missing))
        events[ref] = (t, visible, receipt, missing, other)
    audit = dict(format=batch.format, warnings=batch.warnings, mapping=mapping,
                 complete=c.complete and not batch.warnings, rows=len(rows),
                 available=seen["available"], ingested=seen["ingested"],
                 generated_ids=seen["generated_ids"], missing_fields=seen["missing_fields"])
    return events, audit


def pipeline(c, run, buckets, prediction, trial, estimates):
    """Keep recorded outcomes independent of modeled eligibility."""
    matched, late, unknown, missing, other = (
        len(buckets[key]) for key in ("matched", "late", "unknown", "missing", "other")
    )
    size = matched + late + unknown + missing + other
    stages = []

    def add(label, state, detail, groups=()):
        stages.append(dict(label=label, state=state, detail=detail, groups=groups))

    add("Window", "complete" if c.complete else "unverified",
        f"{size} event(s) in (start, end]. Coverage is "
        + ("attested by the importer." if c.complete else "not confirmed by the importer."),
        tuple(buckets))
    add("Fields", "missing" if missing else ("checked" if size else "empty"),
        f"{missing} unresolved row(s) lack required fields. {other} ruled out by rule filters.",
        ("missing", "other"))
    visibility = ("unknown" if unknown else "late" if late else "visible" if matched else "empty")
    add("Visibility", visibility,
        f"{matched} visible, {late} late, {unknown} unknown for qualifying rows. "
        f"{estimates} use an estimated timestamp. Missing or reversed clocks remain unknown.",
        ("late", "unknown", "matched"))
    add("Execution", run.status, "Recorded execution status. Trial windows retain this status.")
    add("Threshold", ("not evaluated" if run.status != "ok" else
                      "met" if prediction == "MATCH" else
                      "unknown" if prediction == "INSUFFICIENT_EVIDENCE" else "below"),
        f"{matched} eligible row(s) against a minimum of {c.threshold}. "
        "Only a successful run can produce a modeled match.", ("matched",))
    alerts = "unknown" if run.alerts is None else "recorded" if run.alerts else "zero"
    ticket = "unknown" if run.ticket is None else "present" if run.ticket else "absent"
    add("Alerts", "unmodeled" if trial else alerts,
        "Trial does not predict delivery." if trial else
        "Observed alerts: " + (str(run.alerts) if run.alerts is not None else "not supplied"))
    add("Ticket", "unmodeled" if trial else ticket,
        "Trial does not predict ticket creation." if trial else
        "Ticket evidence: " + ticket + ". Absence alone does not identify an integration failure.")
    return stages


class _WindowIndex:
    """Sorted event-time index, returning candidates in original evidence order.

    normalize() supplies UTC-aware datetimes. Bisect preserves the original
    open-left, closed-right clock boundaries without float conversion.
    """
    def __init__(self, events):
        self.entries = list(events.items())
        self.order = sorted(range(len(self.entries)), key=lambda i: self.entries[i][1][0])
        self.times = [self.entries[i][1][0] for i in self.order]

    def between(self, start, end):
        lo = bisect_right(self.times, start)
        hi = bisect_right(self.times, end)
        if lo == 0 and hi == len(self.entries):
            return self.entries
        return (self.entries[i] for i in sorted(self.order[lo:hi]))


def replay(c, events, minutes, trial=False):
    # Short or single-run replays keep the inexpensive direct scan. For larger
    # workloads index event time only; the original eligibility and verdict
    # calculations below are shared. Existing validated pair caps still apply.
    index = _WindowIndex(events) if len(c.runs) > 1 and len(events) * len(c.runs) > 1000 else None
    results = []
    for run in c.runs:
        start = run.end - timedelta(minutes=minutes)
        buckets = {k: [] for k in ("matched", "late", "unknown", "missing", "other")}
        estimates = 0
        selected = (index.between(start, run.end) if index is not None else
                    ((ref, event) for ref, event in events.items() if start < event[0] <= run.end))
        for ref, (t, available, ingested, missing, other) in selected:
            visible = available or (ingested if c.estimate else None)
            if other:
                group = "other"
            elif missing:
                group = "missing"
            elif not visible or visible < t:
                group = "unknown"
            else:
                group = "matched" if visible <= run.at else "late"
                estimates += int(available is None)
            buckets[group].append(ref)
        count = len(buckets["matched"])
        if run.status != "ok":
            result = {"failed": "RUN_FAILED", "suppressed": "SUPPRESSED",
                      "unknown": "EXECUTION_UNKNOWN"}[run.status]
        elif count >= c.threshold:
            result = "MATCH"
        elif buckets["missing"] or buckets["unknown"] or not c.complete:
            result = "INSUFFICIENT_EVIDENCE"
        elif count + len(buckets["late"]) >= c.threshold:
            result = "LATE_ARRIVAL"
        else:
            result = "BELOW_THRESHOLD"
        prediction = result
        stages = pipeline(c, run, buckets, prediction, trial, estimates)
        if not trial and run.alerts is not None:
            if run.alerts > 0:
                result = "NO_TICKET" if run.ticket is False else "ALERT_RECORDED"
            elif result == "MATCH":
                result = "MATCH_WITHOUT_ALERT"
        results.append(dict(at=run.at.isoformat(), start=start.isoformat(), end=run.end.isoformat(),
                            execution=run.status, observed_alerts=None if trial else run.alerts,
                            ticket=None if trial else run.ticket,
                            prediction=prediction, stages=stages, result=result, **buckets))
    return results


def analyze_rule(c, budget):
    events, audit = normalize(c)
    cost = max(1, len(events)) * len(c.runs)
    if cost > budget:
        raise ValueError("Limit all rules together to 250,000 event/run pairs")
    c = c.model_copy(update={"complete":audit["complete"]})
    runs = replay(c, events, c.lookback)
    trial = replay(c, events, c.trial, True) if c.trial else []
    comparison = []
    for minutes, batch in [(c.lookback, runs), (c.trial, trial)]:
        if minutes is None:
            continue
        hits = [r for r in batch if r["prediction"] == "MATCH"]
        refs = [ref for r in hits for ref in r["matched"]]
        comparison.append(dict(minutes=minutes, matches=len(hits), unique_events=len(set(refs)),
                               repeat_event_hits=len(refs)-len(set(refs))))
    diagnostic = dict(id=c.rule_id or c.case_id, profile=c.profile, dependencies=c.dependencies,
                      findings=diagnose(c, runs, events),
                      validation=validate_trial(c, events, runs, trial))
    return cost, diagnostic, dict(tool=NAME, case_id=c.case_id, source=c.source, version=1, comparison=comparison,
                release=RELEASE, profile=c.profile, lookback=c.lookback, threshold=c.threshold,
                import_audit=audit,
                mode="Estimated visibility" if c.estimate else "Explicit visibility only",
                metrics={"Events": len(events), "Runs": len(runs),
                         "Late runs": sum(r["prediction"] == "LATE_ARRIVAL" for r in runs),
                         "Trial matches": sum(r["result"] == "MATCH" for r in trial) if trial else "—"},
                runs=runs, trial=trial,
                timeline=[dict(id=k, time=t.isoformat(), available=a.isoformat() if a else None,
                               ingested=g.isoformat() if g else None, missing=m)
                          for k, (t, a, g, m, _) in events.items()],
                reason="Replay uses (start, end]. A match is a prediction, not proof of alert delivery. "
                       "Missing alerts alone do not establish a gap in the logs.")


def analyze(payload):
    c = Case.model_validate(payload)
    remaining = 250000
    rules = []
    related = []
    for rule in [c, *c.related_rules]:
        cost, diagnostic, output = analyze_rule(rule, remaining)
        remaining -= cost
        if not rules:
            report = output
        else:
            related.append(output)
        rules.append(diagnostic)
    report["diagnostics"] = dict(scope=c.scope, rules=rules, shared=shared_findings(rules))
    report["related_replays"] = related
    return report
