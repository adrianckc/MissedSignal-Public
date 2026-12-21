"""Rule assurance on an explicit set of Enterprise ATT&CK × SIEM targets."""
from collections import Counter, defaultdict
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from benchmark import classify
from engine import Case, PROFILES, RELEASE, Strict, analyze_rule

CATALOG = json.loads((Path(__file__).parent/"attack_data"/"enterprise.json").read_text(encoding="utf8"))
PROFILES_ORDER = ("qradar","sentinel","splunk","elastic","opensearch","wazuh","chronicle",
                  "arcsight","graylog","sumo","generic","custom")
CHECKS = ("execution","telemetry","positive","negative","delivery")
STATES = ("verified","failed","inconclusive","untested","unmapped")
P, F, U = "pass", "fail", "unknown"


class Target(Strict):
    technique: str
    profiles: list[str] = Field(min_length=1, max_length=len(PROFILES_ORDER))
    priority: Literal["P1","P2","P3"] = "P2"


class Example(Strict):
    label: Literal["incident","benign"]
    case: dict


class Mapping(Strict):
    id: str = Field(min_length=1,max_length=100)
    technique: str
    profile: str
    tests: list[Example] = Field(default_factory=list)


class Portfolio(Strict):
    version: int = Field(strict=True,ge=1,le=1)
    scope: list[Target] = Field(min_length=1,max_length=len(CATALOG["techniques"]))
    rules: list[Mapping]

    @model_validator(mode="after")
    def validate_scope(self):
        if len({t.technique for t in self.scope}) != len(self.scope):
            raise ValueError("List each technique once with all its target profiles")
        for t in self.scope:
            if t.technique not in CATALOG["techniques"]:
                raise ValueError("Use an active Enterprise ATT&CK ID from the bundled catalog")
            if len(t.profiles)!=len(set(t.profiles)) or not set(t.profiles)<=set(PROFILES_ORDER):
                raise ValueError("Use distinct supported target profiles")
        scope = {(t.technique,p) for t in self.scope for p in t.profiles}
        seen = set()
        for r in self.rules:
            if (r.technique,r.profile) not in scope:
                raise ValueError("Each rule must map to a scoped target")
            if not r.id.strip() or r.id!=r.id.strip() or (r.profile,r.id) in seen:
                raise ValueError("Use one unique, trimmed rule ID per profile")
            seen.add((r.profile,r.id))
        return self


def combine(values):
    """No mixing complementary evidence from different rules into a pass."""
    values = list(values)
    if F in values:
        return F
    return P if values and all(x==P for x in values) else U


def inspect_test(report, label):
    runs = report["runs"]
    status = combine(P if x["execution"]=="ok" else F if x["execution"]=="failed" else U for x in runs)
    # An absence of alerts on data unavailable at execution is not a negative control.
    visible = any(x["matched"] for x in runs)
    if not visible:
        events = {e["id"]:e for e in report["timeline"]}
        for run in runs:
            at = datetime.fromisoformat(run["at"])
            for ref in run["other"]:
                e = events[ref]
                if (not e["missing"] and e["available"] and
                        datetime.fromisoformat(e["time"]) <= datetime.fromisoformat(e["available"]) <= at):
                    visible = True
                    break
            if visible:
                break
    # A confirmed delay can demonstrate why an incident was missed.
    relevant = visible or (label=="incident" and any(x["late"] for x in runs))
    usable = (report["import_audit"]["complete"] and report["mode"]=="Explicit visibility only"
              and relevant
              and not any(x["missing"] or x["unknown"] for x in runs))
    reliable = status==P and usable
    outcome = classify(report,label) if reliable else "UNKNOWN"
    observed = [r["observed_alerts"] for r in runs]
    mismatch = any(n is not None and bool(n)!=(r["prediction"]=="MATCH")
                   for n,r in zip(observed,runs))
    consistency = U if not reliable else F if mismatch else U if None in observed else P
    return dict(label=label,outcome=outcome,execution=status,telemetry=P if usable else U,
                consistency=consistency,match=any(x["prediction"]=="MATCH" for x in runs),
                predictions=[x["prediction"] for x in runs])


def evaluate_rule(mapping, index, budget):
    tests, identifiers, evidence = [], set(), set()
    signature = None
    context = {"programs":{}}
    for n, sample in enumerate(mapping.tests,1):
        try:
            case = Case.model_validate(sample.case,context=context)
            profile = case.profile.lower()
            if profile not in PROFILES:
                profile = "custom"
            if case.related_rules or profile!=mapping.profile or case.rule_id not in (None,mapping.id):
                raise ValueError("Use a single rule with the mapped ID and profile")
            current = (case.profile.lower(),case.lookback,case.threshold,case.match,case.sigma,case.sigma_yaml,
                       case.mapping,case.table_name,case.records_path,case.estimate)
            if signature is not None and signature!=current:
                raise ValueError("All tests must use the same rule configuration")
            signature = current
            digest = sha256(json.dumps(case.rows,sort_keys=True,allow_nan=False).encode()).digest()
            if case.case_id in identifiers or digest in evidence:
                raise ValueError("Use distinct case IDs and event samples for each test")
            identifiers.add(case.case_id)
            evidence.add(digest)
            cost, diagnostics, replay = analyze_rule(case,budget)
            budget -= cost
            result = inspect_test(replay,sample.label)
            result["findings"] = sorted({f["code"] for f in diagnostics["findings"]})
            tests.append(result)
        except (ValueError,TypeError,KeyError,OverflowError,OSError,RecursionError,csv.Error) as exc:
            # Avoid echoing case content or vendor error messages in the review UI.
            message = str(exc) if type(exc) is ValueError and str(exc).startswith(
                ("Use a single rule","All tests must","Use distinct case","Limit all rules")) else "Invalid case or export"
            raise ValueError(f"Rule {index+1}, test {n}. {message}") from None

    def decision(label):
        return combine(U if t["outcome"]=="UNKNOWN" else P if t["outcome"] in ("TP","TN") else F
                       for t in tests if t["label"]==label)

    delivery = combine(t["consistency"] for t in tests)
    if delivery==P and not any(t["match"] for t in tests):
        delivery = U
    checks = dict(execution=combine(t["execution"] for t in tests),
                  telemetry=combine(t["telemetry"] for t in tests),
                  positive=decision("incident"),negative=decision("benign"),delivery=delivery)
    return dict(index=index,checks=checks,tests=tests),budget


def actions(state,checks,tests):
    if state in ("unmapped","untested"):
        return ["map" if state=="unmapped" else "tests"]
    codes = {c for t in tests for c in t["findings"]}
    result = []
    if checks["execution"]!=P:
        result.append("scheduler" if checks["execution"]==F else "history")
    if checks["telemetry"]!=P:
        result.append("fields" if "FIELD_GAP" in codes else "evidence")
    if checks["positive"]==F:
        result.append("late" if any(t["outcome"]=="FN" and "LATE_ARRIVAL" in t["predictions"]
                                    for t in tests) else "miss")
    if checks["negative"]==F:
        result.append("noise")
    if checks["delivery"]==F:
        result.append("mismatch")
    if checks["positive"]==U or checks["negative"]==U:
        result.append("pair")
    if checks["delivery"]==U:
        result.append("alerts")
    return result


def cell(technique,profile,priority,rules):
    checks = {k:combine(r["checks"][k] for r in rules) for k in CHECKS}
    tests = [t for r in rules for t in r["tests"]]
    state = ("unmapped" if not rules else "untested" if not tests else
             "failed" if F in checks.values() else "inconclusive" if U in checks.values() else "verified")
    return dict(technique=technique,profile=profile,priority=priority,state=state,checks=checks,
                rules=rules,actions=actions(state,checks,tests))


def summarize(cells):
    cells = list(cells)
    counts = Counter(c["state"] for c in cells)
    checks = Counter(v for c in cells for v in c["checks"].values())
    total = len(cells)*len(CHECKS)
    return dict(targets=len(cells), mapped=len(cells)-counts["unmapped"],
                tested=len(cells)-counts["unmapped"]-counts["untested"],
                rules=sum(len(c["rules"]) for c in cells),
                tests=sum(len(r["tests"]) for c in cells for r in c["rules"]),
                states={k:counts[k] for k in STATES},
                passed=checks[P],failed=checks[F],unknown=checks[U],required=total,
                health=round(100*checks[P]/total,1) if checks[P]+checks[F] else None)


def assess(plan):
    grouped = defaultdict(list)
    budget = 250_000
    for i,mapping in enumerate(plan.rules):
        evidence,budget = evaluate_rule(mapping,i,budget)
        grouped[mapping.technique,mapping.profile].append(evidence)
    cells = [cell(t.technique,p,t.priority,grouped[t.technique,p])
             for t in plan.scope for p in t.profiles]
    queue = [i for i,c in enumerate(cells) if c["state"]!="verified"]
    order = ("failed","inconclusive","untested","unmapped")
    queue.sort(key=lambda i:(cells[i]["priority"],order.index(cells[i]["state"]),
                             -list(cells[i]["checks"].values()).count(F),i))
    profiles = {p:summarize(c for c in cells if c["profile"]==p)
                for p in PROFILES_ORDER if any(c["profile"]==p for c in cells)}
    return dict(release=RELEASE,catalog=CATALOG["version"],summary=summarize(cells),
                profiles=profiles,queue=queue,cells=cells)
