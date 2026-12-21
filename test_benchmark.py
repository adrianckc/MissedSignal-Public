"""Checks hand-labeled cases, failure paths, data isolation and version comparisons."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app import app
import benchmark as bench
from corpus import CLOCKS, load, scenarios
from engine import PROFILES, analyze


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.rules = load("rules.json")
        self.gates = load("gates.json")
        self.samples = list(scenarios())

    def test_frozen_story_labels_and_shape(self):
        self.assertEqual(len({x["id"] for x in self.samples}),128)
        self.assertEqual(len({bench.digest(s["case"]["rows"]) for s in self.samples}),128)
        self.assertEqual([x["label"] for x in self.samples],
                         ["incident"]*64+["benign"]*64)
        self.assertEqual(set(CLOCKS),set(PROFILES)|{"custom"})

    def test_reference_boundaries(self):
        # S1 has three timely failures. Exactly at start is excluded.
        expected = {"S1-3-060":("TP","TP"), "S1-3-300":("FN","TP"),
                    "S1-3-420":("FN","TP"), "S1-3-600":("FN","FN"),
                    "S4-3-060":("FN","FN"), "S7-5-060":("FP","TN"),
                    "S5-3-420":("TN","FP")}
        subset = [s for s in self.samples if s["id"] in expected]
        report = bench.evaluate(subset,self.rules,self.gates)
        for name,p in report["profiles"].items():
            self.assertEqual({r["id"]:(r["baseline"],r["candidate"]) for r in p["rows"]},
                             expected,name)

    def test_independent_oracle_not_passed_to_engine(self):
        original = copy.deepcopy(self.samples[0])
        def inspect(case):
            self.assertNotIn("label", case)
            self.assertNotIn("story",case)
            return analyze(case)
        with patch.object(bench,"analyze",side_effect=inspect):
            a = bench.evaluate(self.samples[:1],self.rules,self.gates,False)
            self.assertEqual(original,self.samples[0])
            self.samples[0]["label"] = "benign"
            b = bench.evaluate(self.samples[:1],self.rules,self.gates,False)
        before,after = [r["profiles"]["as-supplied"]["rows"][0] for r in (a,b)]
        self.assertEqual(before["candidate_runs"],after["candidate_runs"])
        self.assertEqual((before["candidate"],after["candidate"]),("FN","TN"))

    def test_known_metrics(self):
        m = bench.score(["TP","TP","TN","FN","FP","FP","FP","UNKNOWN"])
        self.assertEqual(m["accuracy"],3/7)
        self.assertEqual(m["precision"],2/5)
        self.assertEqual(m["recall"],2/3)
        self.assertEqual(m["coverage"],7/8)
        self.assertEqual(m["fpr"],3/4)
        self.assertEqual(m["fnr"],1/3)
        self.assertEqual(m["f1"],.5)
        self.assertEqual(bench.percent(18/64),"28.13%")
        self.assertIsNone(bench.score(["UNKNOWN"])["accuracy"])

    def test_incomplete_runs_do_not_pass_as_negatives(self):
        for status in ("RUN_FAILED","SUPPRESSED","EXECUTION_UNKNOWN","INSUFFICIENT_EVIDENCE"):
            data = {"runs":[{"prediction":status},{"prediction":"BELOW_THRESHOLD"}]}
            self.assertEqual(bench.classify(data,"benign"),"UNKNOWN")
            data["runs"].append({"prediction":"MATCH","observed_alerts":0})
            self.assertEqual(bench.classify(data,"incident"),"TP")

    def test_history_is_not_ground_truth(self):
        data = {"runs":[{"prediction":"LATE_ARRIVAL","result":"ALERT_RECORDED"}]}
        self.assertEqual(bench.classify(data,"incident"),"FN")

    def test_regression_cannot_hide_in_aggregate(self):
        # Same TP, FP, FN and TN totals on both sides, but previously correct cases regressed.
        rows = [dict(baseline=b,candidate=c) for b,c in
                [("TP","FN"),("FN","TP"),("TN","FP"),("FP","TN")]]
        limits = bench.Gates(**dict(self.gates,min_cases=4,max_new_false_positives=0))
        result = bench.compare(rows,limits)
        self.assertEqual(result["baseline"],result["candidate"])
        self.assertEqual(set(result["failures"]),
                         {"New missed incidents","New false positive budget exceeded"})

    def test_unknown_and_undefined_fail_closed(self):
        p = bench.Gates(**self.gates)
        failures = bench.compare([dict(baseline="TP",candidate="UNKNOWN")],p)["failures"]
        self.assertIn("New missed incidents",failures)
        self.assertIn("Too few cases",failures)
        self.assertIn("Inconclusive case budget exceeded",failures)
        self.assertIn("Candidate precision undefined or below floor",failures)

    def test_adapter_divergence_fails_even_without_outcome_change(self):
        def change(case):
            report = analyze(case)
            if case["profile"]=="qradar":
                report["runs"][0]["other"].append("unexpected")
            return report
        with patch.object(bench,"analyze",side_effect=change):
            report = bench.evaluate(self.samples[:1],self.rules,self.gates)
        self.assertTrue(any("qradar" in x and "parity" in x for x in report["failures"]))

    def test_duplicate_and_invalid_inputs(self):
        with self.assertRaises(ValueError):
            bench.evaluate(self.samples[:1]*2,self.rules,self.gates)
        with self.assertRaises(ValueError):
            bench.evaluate([],self.rules,self.gates)
        self.rules["candidate"]["estimate"]=True
        with self.assertRaises(ValueError):
            bench.evaluate(self.samples,self.rules,self.gates)

    def test_cli_local_suite_and_stale_snapshot(self):
        with TemporaryDirectory() as td, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(td)
            samples, output = root/"source.json",root/"results.json"
            samples.write_text(json.dumps(self.samples),encoding="utf8")
            self.assertEqual(bench.main(["--cases",str(samples),"--out",str(output)]),0)
            self.assertFalse(json.loads(output.read_text())["synthetic"])
            self.assertEqual(bench.main(["--cases",str(samples),"--out",str(output)]),2)
            with patch.object(bench,"DASHBOARD",output):
                self.assertEqual(bench.main(["--check"]),1)

    def test_dashboard_drill_down(self):
        client = TestClient(app)
        self.assertEqual(client.get("/benchmark/case/unknown/S1-3-300").status_code,404)
        self.assertEqual(client.get("/benchmark/case/elastic/missing").status_code,404)
        data = client.get("/benchmark/case/sentinel/S1-3-300").json()
        r = analyze(data)
        self.assertEqual(r["runs"][0]["prediction"],"BELOW_THRESHOLD")
        self.assertEqual(r["related_replays"][0]["runs"][0]["prediction"],"MATCH")
        self.assertNotIn("label",data)

    def test_interactive_trial_matches_replay_and_does_not_write(self):
        client = TestClient(app)
        before = bench.DASHBOARD.read_bytes()
        headers = {"X-Local-Review":"1"}
        trial = {"lookback":10,"threshold":9,"exclude_tests":True}
        self.assertEqual(client.post("/benchmark/compare",json=trial).status_code,403)
        bad = client.post("/benchmark/compare",json=dict(trial,threshold=0),headers=headers)
        self.assertEqual(bad.status_code,422)
        with patch("app.httpx.Client") as local_ai:
            report = client.post("/benchmark/compare",json=trial,headers=headers).json()
            local_ai.assert_not_called()
        self.assertIn("New missed incidents",report["profiles"]["splunk"]["failures"])
        sample = client.post("/benchmark/case/splunk/S1-3-060",json=trial,headers=headers).json()
        result = analyze(sample)
        self.assertEqual(result["runs"][0]["prediction"],"MATCH")
        self.assertEqual(result["related_replays"][0]["runs"][0]["prediction"],"BELOW_THRESHOLD")
        self.assertEqual(bench.DASHBOARD.read_bytes(),before)
