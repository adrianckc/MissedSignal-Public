"""Frozen synthetic scenario descriptions, separate from any candidate rule."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib, json

ROOT = Path(__file__).resolve().parent
PROFILES = json.loads((ROOT.parents[1]/"rules/authentication/suite.json").read_text(encoding="utf-8"))["profiles"]
# Offset seconds before scheduled run. All event times and visibility are explicit.
# Labels describe scenario origin, not whether a particular time window matches.
DEV = [
 ("confirmed-fast","incident",[20,90,140],"no",True,False,0),
 ("confirmed-delayed-cluster","incident",[30,560,655],"no",True,False,0),
 ("approved-exercise","benign",[30,580,665],"yes",True,False,0),
 ("ordinary-retries-spread","benign",[25,500,790],"no",True,False,0),
 ("two-failures","benign",[33,99],"no",True,False,0),
 ("incomplete-export","incident",[30,101],"no",False,False,0),
]
HOLDOUT = [
 ("rapid-confirmed","incident",[11,79,211],"no",True,False,0),
 ("ten-minute-boundary-confirmed","incident",[10,321,601],"no",True,False,0),
 ("slow-confirmed","incident",[19,402,697],"no",True,False,0),
 ("slow-confirmed-outside","incident",[18,480,755],"no",True,False,0),
 ("rapid-confirmed-repeat","incident",[66,104,180],"no",True,True,0),
 ("slow-confirmed-repeat","incident",[41,599,702],"no",True,True,0),
 ("authorized-test","benign",[15,441,688],"yes",True,False,0),
 ("benign-wide-retry","benign",[17,430,803],"no",True,False,0),
 ("benign-border-retry","benign",[31,540,683],"no",True,False,0),
 ("two-normal-failures","benign",[51,104],"no",True,False,0),
 ("approved-cluster","benign",[36,77,155,190],"yes",True,True,0),
 ("single-normal-failure","benign",[47],"no",True,False,0),
 ("unknown-incomplete","incident",[13,67],"no",False,False,0),
 ("unknown-approval-evidence","incident",[28,65,140],None,True,False,0),
 ("known-ingestion-delay","incident",[21,98,210],"no",True,False,260),
]

def suite(cases, origin):
    tests=[]
    expected_unknown=[]
    for i,(name,label,offsets,approval,complete,repeat,delay) in enumerate(cases):
        at=origin+timedelta(days=i)
        rows=[]
        for j,s in enumerate(offsets):
            t=at-timedelta(seconds=s)
            rows.append(dict(id=f"{name}-{j}", time=t.isoformat(), ingested=(t+timedelta(seconds=1)).isoformat(),
                             available=(t+timedelta(seconds=2+delay)).isoformat(),
                             app="portal", outcome="failure", authorized_test=approval))
        # Include a visible success so evidence relevance is never based on an empty export.
        t=at-timedelta(seconds=5)
        rows.append(dict(id=f"{name}-context", time=t.isoformat(),ingested=(t+timedelta(seconds=1)).isoformat(),
                         available=(t+timedelta(seconds=2)).isoformat(),app="portal",outcome="success",authorized_test="no"))
        runs=[dict(at=at.isoformat(),end=at.isoformat(),status="ok")]
        if repeat:
            follow=at+timedelta(seconds=60)
            runs.append(dict(at=follow.isoformat(),end=follow.isoformat(),status="ok"))
        tests.append(dict(label=label,case=dict(case_id=name,source="Synthetic scope",rows=rows,complete=complete,runs=runs)))
        if not complete or approval is None:
            expected_unknown.append(name)
    return dict(mode="portable",logsource=dict(category="authentication"),profiles=PROFILES,tests=tests), expected_unknown

def main():
    records={}
    for name,cases,origin in [("development",DEV,datetime(2026,11,1,12,tzinfo=timezone.utc)),
                              ("holdout",HOLDOUT,datetime(2026,11,15,12,tzinfo=timezone.utc))]:
        data,unknown=suite(cases,origin)
        b=(json.dumps(data,indent=2,ensure_ascii=False)+"\n").encode()
        p=ROOT/(name+".json")
        # Freeze existing fixtures; refuse silently rewriting a previous version.
        if p.exists() and p.read_bytes()!=b: raise RuntimeError("frozen suite changed")
        p.write_bytes(b)
        records[name]={"sha256":hashlib.sha256(b).hexdigest(),"families":len(cases),"expected_unknown":unknown}
    (ROOT/"fixture-receipts.json").write_text(json.dumps(records,indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":main()
