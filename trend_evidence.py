"""Turn scoped investigation inputs into one observation per case and detection."""

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import Field, field_validator, ValidationError

from assurance import PROFILES_ORDER
from benchmark import digest
from engine import Case, PROFILES, Strict, analyze_rule
from rule_checks import ERRORS

Zone = Literal["UTC", "HKT"]
STATES = ("detected", "missed", "quiet", "noise", "unknown", "unlabeled")


def review_error(exc):
    """Expose a record position and known fields without returning uploaded text."""
    if isinstance(exc, ValidationError):
        loc = exc.errors(include_input=False)[0]["loc"]
        i = next((n for n in loc if isinstance(n, int)), None)
        prefix = f"Observation {i + 1}. " if i is not None else ""
        known = {
            "options",
            "language",
            "audience",
            "masked",
            "local_ai",
            "history",
            "profile",
            "zone",
            "month",
            "version",
            "records",
            "scope",
            "rule",
            "case",
            "alerts_complete",
            "expected",
            "policy",
            *Policy.model_fields,
        }
        field = next((part for part in reversed(loc) if part in known), "history")
        return prefix + f"Invalid {field}. Check the history schema and report options."
    if type(exc) is ValueError and str(exc).startswith(
        ("Observation ", "Profile is not present", "Duplicate JSON key", "Use regular files")
    ):
        return str(exc)[:180]
    return "Check the input file, JSON format and case evidence."


class Policy(Strict):
    """Illustrative lab thresholds, adjustable per history."""

    min_samples: int = Field(5, strict=True, ge=2, le=500)
    health_floor: int = Field(90, strict=True, ge=1, le=100)
    drop_points: int = Field(15, strict=True, ge=1, le=100)
    latency_seconds: int = Field(120, strict=True, ge=1, le=86400)
    drift_seconds: int = Field(30, strict=True, ge=1, le=86400)
    test_seconds: int = Field(30, strict=True, ge=1, le=86400)
    repeat_days: int = Field(3, strict=True, ge=2, le=90)


def identifier(value):
    if not value.strip() or value.strip() != value or not value.isprintable():
        raise ValueError("Supply a trimmed single-line identifier")
    return value


class Observation(Strict):
    rule: str = Field(min_length=1, max_length=100)
    expected: Literal["alert", "quiet", "unlabeled"] = "unlabeled"
    alerts_complete: bool = Field(False, strict=True)
    case: dict = Field(description="One raw MissedSignal case. See /schema. Split related rules first.")

    _rule = field_validator("rule")(identifier)


class History(Strict):
    version: int = Field(strict=True, ge=1, le=1)
    scope: str = Field(min_length=1, max_length=100)
    records: list[Observation] = Field(min_length=1, max_length=1500)
    policy: Policy = Field(default_factory=Policy)

    _scope = field_validator("scope")(identifier)


class Review(Strict):
    history: History
    zone: Zone = "UTC"
    month: str | None = Field(None, pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")
    profile: str | None = None

    @field_validator("profile")
    @classmethod
    def profile_name(cls, value):
        if value is not None and value not in PROFILES_ORDER:
            raise ValueError("Select a supported profile")
        return value


def calendar_zone(zone):
    return timezone(timedelta(hours=8 if zone == "HKT" else 0))


def verdict(record, report, clocks):
    """Recorded alerts take precedence over all simulated outcomes."""
    runs = report["runs"]
    if record.expected == "unlabeled":
        return "unlabeled"
    if any(run["observed_alerts"] for run in runs):
        return "detected" if record.expected == "alert" else "noise"
    # A zero needs separate attestations for export coverage and delivery history.
    eligible = (
        record.alerts_complete
        and report["import_audit"]["complete"]
        and report["mode"] == "Explicit visibility only"
        and clocks["events"] == len(clocks["search"]) > 0
        and (
            record.expected == "alert"
            or (clocks["visible"] and all(run["execution"] == "ok" for run in runs))
        )
        and all(
            run["observed_alerts"] == 0
            and run["execution"] in ("ok", "failed")
            and not run["unknown"]
            and not run["missing"]
            for run in runs
        )
    )
    if not eligible:
        return "unknown"
    return "missed" if record.expected == "alert" else "quiet"


def signal_codes(state, findings):
    """A diagnostic is a review lead. Collapse repeated findings within a case."""
    codes = set()
    for f in findings:
        key = f["code"]
        if f["level"] == "disputed":
            continue
        if key == "LATE" and (f["level"] != "reproduced" or state != "missed"):
            continue
        if key in ("NO_ALERT", "COUNT") and state != "missed":
            continue
        if key == "ALERT_UNKNOWN" and state not in ("unknown", "unlabeled"):
            continue
        codes.add(key)
    if state == "noise":
        codes.add("NOISE")
    if state == "missed" and not codes:
        codes.add("UNEXPLAINED")
    if state == "unknown" and not codes:
        codes.add("EVIDENCE")
    return sorted(codes)


def delays(report):
    """Sample each row once per rule case, even under overlapping execution windows."""
    seen = {}
    for run in report["runs"]:
        at = datetime.fromisoformat(run["at"])
        for bucket in ("late", "other", "matched", "missing", "unknown"):
            for ref in run[bucket]:
                seen[ref] = at  # Runs are strictly ordered. Keep the final opportunity to observe this row.
    samples = {"events": len(seen), "ingest": [], "search": [], "invalid": 0, "visible": False}
    for event in report["timeline"]:
        if event["id"] not in seen:
            continue
        start = datetime.fromisoformat(event["time"])
        receipt = datetime.fromisoformat(event["ingested"]) if event["ingested"] else None
        visible = datetime.fromisoformat(event["available"]) if event["available"] else None
        if (
            (receipt and receipt < start)
            or (visible and visible < start)
            or (receipt and visible and visible < receipt)
        ):
            samples["invalid"] += 1
            continue
        for key, value in (("ingest", receipt), ("search", visible)):
            if value is not None:
                samples[key].append((value - start).total_seconds())
        if not event["missing"] and visible and visible <= seen[event["id"]]:
            samples["visible"] = True
    return samples


def timing_margin(record, report, clocks, state, threshold):
    """Largest uniform visibility delay that preserves at least one baseline match."""
    runs = report["runs"]
    if (
        state != "detected"
        or not record.alerts_complete
        or not report["import_audit"]["complete"]
        or report["mode"] != "Explicit visibility only"
        or clocks["events"] != len(clocks["search"])
        or any(
            run["execution"] != "ok"
            or run["unknown"]
            or run["missing"]
            or run["observed_alerts"] is None
            or bool(run["observed_alerts"]) != (run["prediction"] == "MATCH")
            for run in runs
        )
    ):
        return None
    times = {e["id"]: datetime.fromisoformat(e["available"]) for e in report["timeline"] if e["available"]}
    # With fixed windows a positive delay can only remove visible rows. A run
    # still qualifies at equality. Surplus rows need not all arrive in time.
    return max(
        (
            datetime.fromisoformat(run["at"]) - sorted(times[ref] for ref in run["matched"])[threshold - 1]
        ).total_seconds()
        for run in runs
        if run["prediction"] == "MATCH"
    )


def observations(review):
    budget = 250000
    context = {"programs": {}}
    seen, copies = set(), set()
    rows = []
    zone = calendar_zone(review.zone)
    for index, record in enumerate(review.history.records):
        try:
            c = Case.model_validate(record.case, context=context)
            if c.related_rules or c.rule_id not in (None, record.rule):
                raise ValueError("Select one rule and retain its original rule ID")
            if c.scope not in (None, review.history.scope):
                raise ValueError("Cannot combine different scopes")
            identifier(c.case_id)
            p = c.profile.lower()
            profile = p if p in PROFILES else "custom"
            identity = (profile, record.rule, c.case_id)
            # Reject aliases of the same evidence even if the user changed label,
            # trial window, alert counts or case ID in a second snapshot.
            evidence = (
                profile,
                record.rule,
                digest(c.rows),
                tuple(r.at.astimezone(timezone.utc) for r in c.runs),
            )
            if identity in seen or evidence in copies:
                raise ValueError("Duplicate case or replay for this rule and profile")
            seen.add(identity)
            copies.add(evidence)
            cost, diagnostics, report = analyze_rule(c, budget)
            budget -= cost
            clocks = delays(report)
            state = verdict(record, report, clocks)
            stamp = c.runs[-1].at.astimezone(zone)
            if stamp.year < 1000:
                raise ValueError("Unsupported calendar year")
            signals = signal_codes(state, diagnostics["findings"])
            if clocks["events"] > len(clocks["search"]) and "CLOCK" not in signals:
                signals.append("CLOCK")
            # A changed schedule, predicate or source mapping makes baseline
            # comparisons less reliable. The fingerprint never appears in reports.
            signature = digest(
                [
                    p,
                    c.lookback,
                    c.threshold,
                    c.match,
                    c.sigma,
                    c.sigma_yaml,
                    c.mapping,
                    c.table_name,
                    c.records_path,
                    c.run_mapping,
                    c.estimate,
                ]
            )
            rows.append(
                dict(
                    index=index,
                    case_id=c.case_id,
                    rule=record.rule,
                    profile=profile,
                    date=stamp.date().isoformat(),
                    month=stamp.date().isoformat()[:7],
                    outcome=state,
                    margin=timing_margin(record, report, clocks, state, c.threshold),
                    signals=signals,
                    clocks=clocks,
                    signature=signature,
                    runs=len(report["runs"]),
                    trial=diagnostics["validation"]["verdict"],
                )
            )
        except ERRORS as exc:
            # Never echo raw parser errors, vendor messages or uploaded content.
            reason = (
                str(exc)
                if type(exc) is ValueError
                and str(exc).startswith(
                    (
                        "Select one rule",
                        "Cannot combine",
                        "Duplicate case",
                        "Limit replay",
                        "Limit all rules",
                        "Unsupported calendar",
                        "Supply a trimmed",
                    )
                )
                else "Invalid case, rule, timestamps or export"
            )
            raise ValueError(f"Observation {index + 1}. {reason}") from None
    return rows
