"""Bounded offline comparison using the existing MissedSignal replay engine."""
from pathlib import Path
from collections import Counter, defaultdict
from statistics import median
import hashlib,json,sys,time
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO))
from rule_checks import Suite, Settings, prepare, run_controls, regressed
from sigma_rules import compile_rule

def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def main():
    split=sys.argv[1]
    if split not in ("development","holdout","legacy"):raise ValueError("invalid split")
    variants=read(ROOT/"variants.json")
    source=(REPO/"rules/authentication/r003.yml").read_text(encoding="utf-8")
    path=(REPO/"rules/authentication/suite.json") if split=="legacy" else ROOT/f"{split}.json"
    if split!="legacy":
        receipt=read(ROOT/"fixture-receipts.json")[split]
        assert hashlib.sha256(path.read_bytes()).hexdigest()==receipt["sha256"]
    data=read(path)
    suite=Suite.model_validate(data)
    cases=prepare(suite,len(variants))
    program=compile_rule(source)
    results={}
    baseline=None
    for n,v in enumerate(variants,1):
        name=v["id"];s=Settings(source=source,lookback=v["lookback"],threshold=v["threshold"])
        durations=[]
        for _ in range(3):
            start=time.perf_counter();rows,_=run_controls(cases,s,n,program,250000);durations.append(time.perf_counter()-start)
        if baseline is None: baseline=rows
        groups=defaultdict(set)
        for r in rows:groups[r["case_id"]].add(r["outcome"])
        family_counts=Counter(next(iter(x)) if len(x)==1 else "PROFILE_DIVERGENCE" for x in groups.values())
        result={"lookback":s.lookback,"threshold":s.threshold,"group_outcomes":{k:sorted(v) for k,v in groups.items()},
                "family_counts":dict(family_counts),"profile_counts":dict(Counter(r["outcome"] for r in rows)),
                "repeat_event_hits":sum(r["repeats"] for r in rows),
                "regressed_vs_r3":sum(regressed(b,a) for b,a in zip(baseline,rows,strict=True)),
                "median_wall_ms":round(median(durations)*1000,2),"rows":rows}
        results[name]=result
        print(name,result["family_counts"],"repeat",result["repeat_event_hits"],"regressions",result["regressed_vs_r3"],"ms",result["median_wall_ms"])
    target=ROOT/f"{split}-results.json"
    if "--verify" in sys.argv[2:]:
        expected=read(target)
        def semantic(data):
            return {name:{k:v for k,v in row.items() if k!="median_wall_ms"} for name,row in data.items()}
        assert semantic(results)==semantic(expected), "frozen replay evidence changed"
    else:
        target.write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":main()
