"""Shared Detection-as-Code controls, replay and scoring. No vendor or model calls."""

from collections import Counter
import csv
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from assurance import CATALOG, Example, PROFILES_ORDER, inspect_test
from benchmark import digest, score
from corpus import CLOCKS, encode
from engine import Case, Strict, analyze_rule
from sigma_rules import LOG_KEYS

# The first four criteria describe the rule. The last six are mandatory.
CRITERIA = {
    "description": ("Purpose documented", "已記錄偵測目的"),
    "falsepositives": ("Benign explanations documented", "已記錄可能誤報原因"),
    "technique": ("Active ATT&CK technique", "有效 ATT&CK 技術編號"),
    "severity": ("Severity assigned", "已指定嚴重程度"),
    "status": ("Test or stable status", "狀態為測試或穩定"),
    "controls": ("Both labels on every profile", "每種格式均有異常及正常對照"),
    "evidence": ("Conclusive replay evidence", "重播證據足夠"),
    "positive": ("All incidents detected", "所有異常案例均命中"),
    "negative": ("All benign cases rejected", "所有正常案例均無命中"),
    "regression": ("No regressions against approved rule", "相對獲批版本沒有退步"),
}
REQUIRED = ("status", "controls", "evidence", "positive", "negative", "regression")
MIN_SCORE = 90
ERRORS = (ValueError, TypeError, KeyError, OverflowError, IndexError, OSError, RecursionError, csv.Error)


class Suite(Strict):
    mode: Literal["portable", "exports"]
    logsource: dict[str, str]
    profiles: list[str] = Field(min_length=1, max_length=len(PROFILES_ORDER))
    tests: list[Example] = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def scope(self):
        if not self.logsource or set(self.logsource) - LOG_KEYS:
            raise ValueError("Declare the category, product or service of the scoped evidence")
        if len(self.profiles) != len(set(self.profiles)) or set(self.profiles) - set(PROFILES_ORDER):
            raise ValueError("Use distinct supported profiles")
        return self


class Settings(Strict):
    source: str = Field(min_length=1, max_length=32768)
    lookback: int = Field(strict=True, ge=1, le=10080)
    threshold: int = Field(strict=True, ge=1, le=250000)


def portable(case, profile):
    """Encode canonical fixtures only. Never overwrite a vendor column or infer precision."""
    rows = case["rows"]
    if not isinstance(rows, list) or not rows or not all(isinstance(x, dict) for x in rows):
        raise ValueError
    if any(k in case for k in ("mapping", "profile", "table_name", "records_path", "run_mapping")):
        raise ValueError
    reserved = {key.split(".")[0].casefold() for key in CLOCKS[profile]} - {"time", "ingested"}
    for row in rows:
        if row.keys() != rows[0].keys() or reserved.intersection(k.casefold() for k in row):
            raise ValueError
        for column in ("time", "ingested"):
            timestamp = datetime.fromisoformat(row[column])
            if timestamp.tzinfo is None or timestamp.microsecond:
                raise ValueError
    # Column order must match the positional row arrays even when JSON key order differs.
    ordered = [{k: row[k] for k in rows[0]} for row in rows]
    return encode(dict(case, rows=ordered), profile)


def prepare(suite, revisions):
    """Keep the same controls, field mappings and execution history across all revisions."""
    prepared, ids, evidence, mappings = [], set(), set(), {}
    if suite.mode == "portable":
        # Account for expansion before making up to twelve copies of a large fixture.
        events = sum(len(t.case["rows"]) for t in suite.tests if isinstance(t.case.get("rows"), list))
        if events * len(suite.profiles) * revisions > 250_000:
            raise ValueError("Limit all rules together to 250,000 event/run pairs")
    allowed = {
        "case_id",
        "source",
        "profile",
        "rows",
        "mapping",
        "table_name",
        "records_path",
        "complete",
        "runs",
        "run_mapping",
        "estimate",
    }
    for index, test in enumerate(suite.tests, 1):
        case = test.case
        try:
            if (
                set(case) - allowed
                or not isinstance(case.get("case_id"), str)
                or not case["case_id"].strip()
            ):
                raise ValueError
            profiles = suite.profiles if suite.mode == "portable" else [case.get("profile", "generic")]
            for p in profiles:
                if p not in suite.profiles:
                    raise ValueError
                if (len(prepared) + 1) * revisions > 4096:
                    raise ValueError("Limit the history to 4,096 control evaluations")
                signature = digest(
                    {k: case.get(k) for k in ("mapping", "table_name", "records_path", "run_mapping")}
                )
                if mappings.setdefault(p, signature) != signature:
                    raise ValueError("Each profile needs a single field mapping")
                key = (p, case["case_id"])
                data = (p, digest(case["rows"]))
                if key in ids or data in evidence:
                    raise ValueError("Use distinct case IDs and evidence per profile")
                ids.add(key)
                evidence.add(data)
                payload = portable(case, p) if suite.mode == "portable" else case
                prepared.append((p, test.label, payload))
        except ERRORS as exc:
            reason = (
                str(exc)
                if type(exc) is ValueError
                and str(exc).startswith(("Limit the history", "Each profile", "Use distinct case"))
                else "Check the control schema and profile"
            )
            raise ValueError(f"Control {index}. {reason}") from None
    return prepared


def as_case(payload, settings, number):
    return dict(
        payload,
        sigma_yaml=settings.source,
        lookback=settings.lookback,
        threshold=settings.threshold,
        rule_id=f"R{number}",
    )


def run_controls(prepared, revision, number, program, budget):
    rows = []
    for i, (p, label, payload) in enumerate(prepared, 1):
        try:
            case = Case.model_validate(
                as_case(payload, revision, number), context={"programs": {revision.source: program}}
            )
            if any(run.alerts is not None or run.ticket is not None for run in case.runs):
                raise ValueError("Remove recorded alerts and tickets from counterfactual tests")
            cost, _, report = analyze_rule(case, budget)
            budget -= cost
            result = inspect_test(report, label)
            outcome = result["outcome"]
            if "INSUFFICIENT_EVIDENCE" in result["predictions"]:
                outcome = "UNKNOWN"
            rows.append(
                dict(
                    profile=p,
                    label=label,
                    case_id=case.case_id,
                    outcome=outcome,
                    predictions=result["predictions"],
                    repeats=report["comparison"][0]["repeat_event_hits"],
                )
            )
        except ERRORS as exc:
            reason = (
                str(exc)
                if type(exc) is ValueError
                and str(exc).startswith(("Remove recorded", "Limit all rules", "Limit replay"))
                else "Invalid test case or export"
            )
            raise ValueError(f"R{number}, replay {i}. {reason}") from None
    return rows, budget


def regressed(before, after):
    return (before["outcome"] in ("TP", "TN") and before["outcome"] != after["outcome"]) or after[
        "repeats"
    ] > before["repeats"]


def technique_tags(data):
    return list(
        dict.fromkeys(
            t[7:].upper()
            for t in data.get("tags", [])
            if t.lower().startswith("attack.t") and len(t) > 8 and t[8].isdigit()
        )
    )


def grade(data, profiles, rows, approved):
    incident = [r for r in rows if r["label"] == "incident"]
    benign = [r for r in rows if r["label"] == "benign"]
    tags = technique_tags(data)

    def useful(s):
        return s.strip().casefold() not in ("", "unknown", "n/a", "none", "todo", "tbd", "-")

    labels = {(r["profile"], r["label"]) for r in rows}
    checks = dict(
        description=useful(data.get("description", "")),
        falsepositives=any(useful(s) for s in data.get("falsepositives", [])),
        technique=bool(tags) and all(t in CATALOG["techniques"] for t in tags),
        severity="level" in data,
        status=data.get("status") in ("test", "stable"),
        controls=all((p, label) in labels for p in profiles for label in ("incident", "benign")),
        evidence=all(r["outcome"] != "UNKNOWN" for r in rows),
        positive=bool(incident) and all(r["outcome"] == "TP" for r in incident),
        negative=bool(benign) and all(r["outcome"] == "TN" for r in benign),
        regression=approved is None
        or not any(regressed(b, a) for b, a in zip(approved, rows, strict=True)),
    )
    points = sum(checks.values()) * 10
    failures = [k for k in REQUIRED if not checks[k]]
    if points < MIN_SCORE:
        failures.append("score")
    return dict(checks=checks, points=points, failures=failures, passed=not failures)


def compare_controls(before, after, profiles):
    rows = []
    for i, r in enumerate(after):
        prior = before[i] if before else None
        change = (
            "initial"
            if not prior
            else "regressed"
            if regressed(prior, r)
            else "improved"
            if prior["outcome"] != r["outcome"] and r["outcome"] in ("TP", "TN")
            else "changed"
            if (prior["predictions"], prior["repeats"]) != (r["predictions"], r["repeats"])
            else "unchanged"
        )
        rows.append(
            dict(
                r,
                index=i,
                before=prior["outcome"] if prior else None,
                prior_repeats=prior["repeats"] if prior else None,
                change=change,
            )
        )

    def summary(items):
        counts = Counter(x["change"] for x in items)
        return dict(
            total=len(items),
            before=score(x["before"] for x in items) if before else None,
            after=score(x["outcome"] for x in items),
            regressed=counts["regressed"],
            improved=counts["improved"],
            changed=counts["changed"],
        )

    return dict(
        rows=rows,
        summary=summary(rows),
        profiles={p: summary([x for x in rows if x["profile"] == p]) for p in profiles},
    )


def changes(old, new, old_data, new_data):
    """Compare parsed fields, independent of YAML ordering. Keep text-only edits visible."""
    if old is None:
        return []
    result = []

    def walk(path, left, right):
        if isinstance(left, dict) and isinstance(right, dict):
            for k in sorted(set(left) | set(right)):
                walk([*path, k], left.get(k), right.get(k))
        elif left != right:
            result.append(dict(path=path, before=left, after=right))

    walk(["sigma"], old_data, new_data)
    for key in ("threshold", "lookback"):
        walk([key], getattr(old, key), getattr(new, key))
    if old_data == new_data and old.source != new.source:
        result.append(dict(path=["text"], before=None, after=None))
    return result
