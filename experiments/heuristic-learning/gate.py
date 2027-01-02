"""Reject candidates with a new false positive, lost correct label, or extra repeats."""
import json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def gate(data):
    b=data["approved-r3"]; candidate=data["hl-12m"]; simple=data["simple-15m"]
    checks={
        "strictly_fewer_misses":candidate["family_counts"].get("FN",0)<b["family_counts"].get("FN",0),
        "no_new_false_positives":candidate["family_counts"].get("FP",0)<=b["family_counts"].get("FP",0),
        "no_more_repeats":candidate["repeat_event_hits"]<=b["repeat_event_hits"],
        "no_regressions":candidate["regressed_vs_r3"]==0,
        "no_unknown_reclassification":all(candidate["group_outcomes"][key]==["UNKNOWN"] for key,val in b["group_outcomes"].items() if val==["UNKNOWN"]),
        "fewer_false_positives_than_naive":candidate["family_counts"].get("FP",0)<simple["family_counts"].get("FP",0),
        "no_profile_divergence":candidate["family_counts"].get("PROFILE_DIVERGENCE",0)==0,
    }
    return {"checks":checks,"promote":all(checks.values())}
if __name__=="__main__":
    data=json.loads((ROOT/"holdout-results.json").read_text(encoding="utf-8"))
    result=gate(data)
    print(json.dumps(result,indent=2))
    target=ROOT/"gate-result.json"
    if "--verify" in sys.argv[1:]:
        assert result==json.loads(target.read_text(encoding="utf-8")), "gate result changed"
    else:
        target.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    # The lab is expected to reject the candidate, not change the production rule.
    assert not result["promote"]
