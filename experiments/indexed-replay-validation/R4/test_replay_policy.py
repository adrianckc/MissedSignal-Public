"""Run from a patched source copy. Never regenerate the frozen v1.0.0 digests."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd()))
import engine
from test_indexed_replay import cases, generated, digest, REFERENCE

def canonical(report):
    return json.dumps(report,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))

class Policy(unittest.TestCase):
    def test_startup(self):
        for value in (None,"guarded","scan","current","typo",""):
            env=dict(os.environ)
            env.pop("MISSEDSIGNAL_REPLAY",None)
            if value is not None:
                env["MISSEDSIGNAL_REPLAY"]=value
            result=subprocess.check_output([sys.executable,"-B","-c",
                "import engine,os; os.environ['MISSEDSIGNAL_REPLAY']='changed'; print(engine._REPLAY_MODE)"],
                text=True,env=env)
            self.assertEqual(result.strip(),value if value is not None else "current")

    def test_dispatch(self):
        # Counts are independent, explicit expectations, not copies of dispatch conditions.
        for n,q,current,guarded in [(10,3,0,0),(2000,1,0,0),(111,9,0,0),(125,8,0,0),
                                   (77,13,1,1),(501,2,1,0),(3,500,1,0),(31,33,1,0),
                                   (32,32,1,1),(150,7,1,1),(400,3,1,0),(400,4,1,0),(400,5,1,0),(400,6,1,1),
                                   (16384,6,1,1),(16385,6,1,0),(150,8,1,1),(1000,250,1,1)]:
            c=engine.Case.model_validate(generated(n,q,5,seed=41))
            events,_=engine.normalize(c)
            for mode,count in (("scan",0),("typo",0),("current",current),("guarded",guarded)):
                with self.subTest(n=n,q=q,mode=mode), patch.object(engine,"_REPLAY_MODE",mode), \
                     patch.object(engine,"_WindowIndex",wraps=engine._WindowIndex) as index:
                    report=engine.replay(c,events,c.lookback)
                    self.assertEqual(index.call_count,count)
                    if mode=="scan":
                        expected=report
                    else:
                        self.assertEqual(report,expected)

    def test_frozen_and_cross_mode(self):
        frozen=json.loads(REFERENCE.read_text(encoding="utf8"))["reports"]
        seen=set()
        for key,payload in cases():
            self.assertNotIn(key,seen)
            seen.add(key)
            for mode in ("scan","guarded","current"):
                with patch.object(engine,"_REPLAY_MODE",mode):
                    report=engine.analyze(deepcopy(payload))
                    self.assertEqual(digest(report),frozen[key],(key,mode))
                    if mode=="scan":
                        exact=canonical(report)
                    else:
                        self.assertEqual(canonical(report),exact,(key,mode))
        self.assertEqual(seen,set(frozen))
        self.assertEqual(len(seen),3131)

    def test_trial_related_and_ticket(self):
        primary=generated(150,8,5,seed=41)
        primary.update(rule_id="A",scope="demo",trial=10)
        primary["runs"][2].update(alerts=1,ticket=False)
        related=generated(501,2,1,seed=42)
        related.update(rule_id="B",scope="demo",case_id=primary["case_id"],trial=5)
        primary["related_rules"]=[related]
        for mode,builds in (("scan",0),("guarded",2),("current",4)):
            with patch.object(engine,"_REPLAY_MODE",mode), patch.object(
                    engine,"_WindowIndex",wraps=engine._WindowIndex) as index:
                report=engine.analyze(deepcopy(primary))
                self.assertEqual(index.call_count,builds)
                self.assertEqual(report["runs"][2]["result"],"NO_TICKET")
                self.assertIsNone(report["trial"][2]["ticket"])
                if mode=="scan":
                    expected=canonical(report)
                else:
                    self.assertEqual(canonical(report),expected)

    def test_exact_edges_order_and_ties(self):
        end=datetime(1969,12,31,23,59,30,tzinfo=timezone.utc)
        us=timedelta(microseconds=1)
        start=end-timedelta(minutes=1)
        stamps=[end,start,start+us,end+us,start-us,end]
        events={str(i):(t,t,None,[],False) for i,t in enumerate(stamps)}
        selected=engine._WindowIndex(events).between(start.astimezone(timezone(timedelta(hours=8))),end)
        self.assertEqual([ref for ref,event in selected],["0","2","5"])

    def test_ordered_and_late_inversion(self):
        for n,q in ((501,2),(400,3),(1000,4),(1000,5),(16384,5),(16385,5)):
            c=engine.Case.model_validate(generated(n,q,1,seed=19))
            events,_=engine.normalize(c)
            items=sorted(events.items(),key=lambda pair:pair[1][0])
            for where in ("none","first","last"):
                ordered=items.copy()
                if where=="last":
                    ordered[-2:]=ordered[-2:][::-1]
                if where=="first":
                    ordered[0],ordered[1]=ordered[1],ordered[0]
                values=dict(ordered)
                with self.subTest(n=n,q=q,where=where), patch.object(engine,"_REPLAY_MODE","guarded"):
                    idx=engine._choose_index(values,q)
                    if where=="none" and n<=16384:
                        self.assertIsInstance(idx,engine._OrderedWindows)
                    else:
                        self.assertIsNone(idx)
                    for trial in (True,False):
                        for minutes in (1,10080):
                            got=engine.replay(c,values,minutes,trial)
                            with patch.object(engine,"_REPLAY_MODE","scan"):
                                self.assertEqual(got,engine.replay(c,values,minutes,trial))

    def test_equal_times_and_overlap(self):
        t=datetime(1969,12,31,tzinfo=timezone.utc)
        events={str(i):(t+timedelta(microseconds=i//3),None,None,[],False) for i in range(501)}
        with patch.object(engine,"_REPLAY_MODE","guarded"):
            ordered=engine._choose_index(events,5)
            reverse=dict(reversed(list(events.items())))
            shuffled=engine._choose_index(reverse,9)
            self.assertIsInstance(ordered,engine._OrderedWindows)
            for idx,ev in ((ordered,events),(shuffled,reverse)):
                for a,b in ((0,166),(-1,73),(99,180),(-1,180),(0,1),(166,170),
                            (13,148),(16,99),(3,87),(15,16),(-3,-1),(122,166)):
                    lo=t+timedelta(microseconds=a)
                    hi=t+timedelta(microseconds=b)
                    self.assertEqual(list(idx.between(lo,hi)),
                                     [(k,v) for k,v in ev.items() if lo<v[0]<=hi])

    def test_no_dispatch_for_tiny(self):
        for n,q in ((1,1),(10,3),(111,9),(125,8),(10000,1)):
            c=engine.Case.model_validate(generated(n,q,1,seed=17))
            events,_=engine.normalize(c)
            with patch.object(engine,"_choose_index",side_effect=AssertionError("unexpected index dispatch")):
                for mode in ("guarded","scan","current"):
                    with patch.object(engine,"_REPLAY_MODE",mode):
                        engine.replay(c,events,1)

    def test_no_request_override(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            engine.analyze(dict(generated(10,3,5),MISSEDSIGNAL_REPLAY="guarded"))

if __name__=="__main__":
    unittest.main(verbosity=2)
