"""Offline rule regression runner. Python benchmark.py --check reproduces CI."""
import argparse
from collections import Counter
import csv
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Literal

from pydantic import Field, ValidationError

from corpus import CLOCKS, ROOT, encode, load, scenarios
from engine import Strict, analyze

APP = ROOT.parent
DASHBOARD = APP / "static" / "benchmark.json"
SUMMARY = ROOT / "RESULTS.md"
OUTCOMES = ("TP","FP","FN","TN","UNKNOWN")


class Version(Strict):
    name: str = Field(min_length=1, max_length=100)
    lookback: int = Field(strict=True, ge=1, le=10080)
    threshold: int = Field(strict=True, ge=1)
    match: dict[str,str] = Field(min_length=1)


class Pair(Strict):
    baseline: Version
    candidate: Version


class Trial(Strict):
    lookback: int = Field(strict=True, ge=1, le=10080)
    threshold: int = Field(strict=True, ge=1, le=100)
    exclude_tests: bool = Field(strict=True)

    def pair(self):
        pair = load("rules.json")
        match = {"outcome":"failure"}
        if self.exclude_tests:
            match["authorized_test"] = "no"
        pair["candidate"] = dict(name="Interactive trial", lookback=self.lookback,
                                 threshold=self.threshold, match=match)
        return pair


class Gates(Strict):
    min_cases: int = Field(strict=True, ge=1)
    max_new_misses: int = Field(strict=True, ge=0)
    max_new_false_positives: int = Field(strict=True, ge=0)
    max_extra_false_positives: int = Field(strict=True, ge=0)
    max_unknown: int = Field(strict=True, ge=0)
    min_recall: float = Field(ge=0, le=1)
    min_precision: float = Field(ge=0, le=1)


class Sample(Strict):
    id: str = Field(min_length=1, max_length=100)
    story: str = Field(default="Local case", max_length=140)
    label: Literal["incident","benign"]
    case: dict


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",",":"),
                             allow_nan=False).encode()).hexdigest()


def versions(raw):
    pair = Pair.model_validate(raw)
    if pair.baseline.name == pair.candidate.name:
        raise ValueError("Use distinct version names")
    return pair.model_dump()


def apply_version(case, rule):
    if case.get("related_rules"):
        raise ValueError("Use one scoped rule per benchmark case")
    payload = dict(case)
    for key in ("sigma","sigma_yaml","match","threshold","lookback","trial","rule_id"):
        payload.pop(key,None)
    return dict(payload,rule_id=rule["name"],match=rule["match"],
                lookback=rule["lookback"],threshold=rule["threshold"])


def inspect_case(profile, key, trial=None):
    if profile not in CLOCKS:
        raise KeyError(profile)
    sample = next((s for s in scenarios() if s["id"] == key),None)
    if not sample:
        raise KeyError(key)
    case = dict(encode(sample["case"],profile),scope="synthetic")
    pair = versions(trial.pair() if trial else load("rules.json"))
    return dict(apply_version(case,pair["baseline"]),
                related_rules=[apply_version(case,pair["candidate"])])


def classify(report, label):
    predictions = {run["prediction"] for run in report["runs"]}
    if "MATCH" in predictions:
        return "TP" if label == "incident" else "FP"
    if predictions - {"BELOW_THRESHOLD","LATE_ARRIVAL"}:
        return "UNKNOWN"
    return "FN" if label == "incident" else "TN"


def score(outcomes):
    counts = Counter(outcomes)
    tp, fp, fn, tn, unknown = (counts[k] for k in OUTCOMES)
    known = tp+fp+fn+tn

    def ratio(n, d):
        return n/d if d else None

    return {**{k:counts[k] for k in OUTCOMES}, "accuracy":ratio(tp+tn,known),
            "precision":ratio(tp,tp+fp), "recall":ratio(tp,tp+fn),
            "f1":ratio(2*tp,2*tp+fp+fn), "fpr":ratio(fp,fp+tn), "fnr":ratio(fn,tp+fn),
            "coverage":ratio(known,known+unknown)}


def compare(rows, policy):
    before, after = (score(r[key] for r in rows) for key in ("baseline","candidate"))
    changes = Counter(f"{r['baseline']} → {r['candidate']}" for r in rows
                      if r["baseline"] != r["candidate"])
    failures = []
    if len(rows) < policy.min_cases:
        failures.append("Too few cases")
    if changes["TP → FN"] + changes["TP → UNKNOWN"] > policy.max_new_misses:
        failures.append("New missed incidents")
    if changes["TN → FP"] + changes["UNKNOWN → FP"] > policy.max_new_false_positives:
        failures.append("New false positive budget exceeded")
    if after["FP"] - before["FP"] > policy.max_extra_false_positives:
        failures.append("False positive budget exceeded")
    if max(before["UNKNOWN"],after["UNKNOWN"]) > policy.max_unknown:
        failures.append("Inconclusive case budget exceeded")
    for metric in ("recall","precision"):
        if after[metric] is None or after[metric] < getattr(policy,"min_"+metric):
            failures.append("Candidate "+metric+" undefined or below floor")
    return dict(baseline=before,candidate=after,changes=dict(sorted(changes.items())),
                failures=failures)


def evaluate(samples, pair, policy, synthetic=True):
    pair = versions(pair)
    policy = Gates.model_validate(policy)
    samples = [Sample.model_validate(s).model_dump() for s in samples]
    if not samples or len({s["id"] for s in samples}) != len(samples):
        raise ValueError("Provide nonempty samples with unique IDs")
    profiles = list(CLOCKS) if synthetic else ["as-supplied"]
    results = {}
    reference = {}
    failures = []
    for profile in profiles:
        rows = []
        for s in samples:
            row = {k:s[k] for k in ("id","story","label")}
            case = encode(s["case"],profile) if synthetic else s["case"]
            for key, version in pair.items():
                report = analyze(apply_version(case,version))
                row[key] = classify(report,s["label"])
                row[key+"_runs"] = [r["prediction"] for r in report["runs"]]
                if synthetic:
                    signature = [(r["prediction"], r["matched"], r["late"], r["missing"],
                                  r["unknown"], r["other"]) for r in report["runs"]]
                    base = reference.setdefault((s["id"],key),signature)
                    if base != signature:
                        failures.append(f"{profile} / {s['id']} / {key}: replay parity")
            rows.append(row)
        result = compare(rows,policy)
        failures.extend(f"{profile}: {reason}" for reason in result["failures"])
        results[profile] = dict(result, rows=rows)
    return dict(synthetic=synthetic, cases=len(samples), profiles=results,
                evaluations=len(samples)*len(profiles)*2, rules=pair, gates=policy.model_dump(),
                corpus_sha256=digest(samples), rules_sha256=digest(pair), failures=failures)


def percent(n):
    if n is None:
        return "n/a"
    return str((Decimal(str(n))*100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))+"%"


def markdown(report):
    r = next(iter(report["profiles"].values()))
    lines = ["# MissedSignal regression results", "",
             f"{report['cases']} labeled cases · {len(report['profiles'])} profiles · "
             f"{report['evaluations']} rule evaluations", "",
             "Quality gates: "+("FAIL" if report["failures"] else "PASS"), "",
             "The table counts each case once on the first profile. See JSON for each profile.",
             "", "| Metric | Baseline | Candidate |","|---|---:|---:|"]
    for key in r["baseline"]:
        vals = [r[version][key] for version in ("baseline","candidate")]
        a,b = (str(x) if key in OUTCOMES else percent(x) for x in vals)
        lines.append(f"| {key} | {a} | {b} |")
    lines.extend(["","## Changed classifications",""])
    lines.extend(f"- {k}: {v}" for k,v in r["changes"].items())
    if report["synthetic"]:
        lines.extend(["","Synthetic lab scenarios only. Re-encoding does not add independent cases.",
                      "This measures decisions against scenario labels, not production effectiveness."])
    lines.extend(["",f"Corpus SHA-256: `{report['corpus_sha256']}`",
                  "",f"Rules SHA-256: `{report['rules_sha256']}`",""])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules",type=Path,help="Pair of rule versions")
    parser.add_argument("--cases",type=Path,help="JSON array of labeled, already scoped cases")
    parser.add_argument("--gates",type=Path,help="Local gate policy")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check",action="store_true",help="Compare to committed reports")
    group.add_argument("--refresh",action="store_true",help="Regenerate built-in reports for review")
    group.add_argument("--out",type=Path,help="Create a new JSON file")
    args = parser.parse_args(argv)
    if (args.refresh or args.check) and (args.rules or args.cases or args.gates):
        parser.error("Only the built-in suite can check or refresh committed reports")

    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))

    try:
        data = read(args.cases) if args.cases else list(scenarios())
        if not isinstance(data,list):
            raise ValueError("Expected a JSON array of samples")
        report = evaluate(data, read(args.rules or ROOT/"rules.json"),
                          read(args.gates or ROOT/"gates.json"), synthetic=not args.cases)
        body = json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n"
        summary = markdown(report)
        print(summary.replace("→","->").replace("·","/"))
        if args.out:
            with args.out.open("x",encoding="utf8",newline="\n") as f:
                f.write(body)
        if report["failures"]:
            print(*report["failures"][:20],sep="\n",file=sys.stderr)
            return 1
        for path, text in ((DASHBOARD,body),(SUMMARY,summary)):
            if args.refresh:
                path.write_text(text,encoding="utf8",newline="\n")
            if args.check and (not path.is_file() or path.read_text(encoding="utf8") != text):
                print(f"Regression snapshot changed: {path.name}",file=sys.stderr)
                return 1
        return 0
    except (ValueError, TypeError, KeyError, OSError, OverflowError, csv.Error, ValidationError) as exc:
        print("Invalid benchmark:", str(exc)[:300],file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
