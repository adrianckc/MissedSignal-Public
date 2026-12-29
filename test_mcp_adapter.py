"""Adapter checks run with base dependencies only (no MCP SDK required)."""
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from engine import analyze
from mcp_server import DEMOS, VIEWS, INPUT_LIMIT, OUTPUT_LIMIT, _demo, _compact, _fits, evaluate

ROOT = Path(__file__).resolve().parent


def large_case():
    # 250 rows x 20 executions stays below the core pair cap but the full
    # timing result, which repeats exact evidence IDs, exceeds the adapter cap.
    base = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    stamp = lambda dt: dt.isoformat()
    return {
        "case_id": "synthetic-large", "source": "Synthetic", "profile": "generic",
        "rows": [{"id": f"synthetic-{i:03}-" + "x"*75, "time": stamp(base), "available": stamp(base),
                  "outcome": "success"} for i in range(250)],
        "match": {"outcome": "success"}, "complete": True, "lookback": 60, "threshold": 1,
        "runs": [{"at": stamp(base+timedelta(minutes=i+1)), "end": stamp(base+timedelta(minutes=i+1)),
                  "status": "ok", "alerts": None} for i in range(20)],
    }


class Adapter(TestCase):
    def test_all_demos_match_existing_engine_without_mutation(self):
        for key, name in DEMOS.items():
            with self.subTest(example=key):
                payload = json.loads((ROOT/"examples"/name).read_text(encoding="utf8"))
                report = analyze(payload)
                self.assertEqual(_demo(key), payload)
                outputs = {op: evaluate(op, example=key) for op in VIEWS}
                for result in outputs.values():
                    self.assertEqual(result["case_id"], report["case_id"])
                    self.assertTrue(result["human_review_required"])
                    self.assertFalse(result["operational_approval_granted"])
                    self.assertEqual(result["engine_release"], report["release"])
                    self.assertLessEqual(len(_compact(result)), OUTPUT_LIMIT)
                self.assertEqual(outputs["review_diagnostics"]["result"], report["diagnostics"])
                for i, r in enumerate([report, *report["related_replays"]]):
                    s = outputs["replay_summary"]["result"]["rules"][i]
                    self.assertEqual(s["metrics"], r["metrics"])
                    self.assertEqual(s["import_audit"], r["import_audit"])
                    self.assertEqual(s["comparison"], r["comparison"])
                    q = outputs["compare_recorded_modeled"]["result"]["rules"][i]
                    self.assertEqual(q["recorded_runs"][0]["observed_alerts"], r["runs"][0]["observed_alerts"])
                    self.assertEqual([v["prediction"] for v in q["recorded_runs"]], [v["prediction"] for v in r["runs"]])
                    self.assertEqual([v["prediction"] for v in q["trial_simulations"]], [v["prediction"] for v in r["trial"]])
                    t = outputs["inspect_evidence_timing"]["result"]["rules"][i]
                    self.assertEqual(t["timeline"], r["timeline"])
                    for view, runs in [("recorded_runs",r["runs"]),("trial_simulations",r["trial"])]:
                        for actual, original in zip(t[view], runs, strict=True):
                            self.assertEqual({k: original[k] for k in actual}, actual)

    def test_late_arrival_recorded_not_simulated(self):
        s = evaluate("replay_summary", example="late-arrival")["result"]["rules"][0]
        self.assertEqual(s["metrics"], {"Events":2,"Runs":3,"Late runs":1,"Trial matches":1})
        c = evaluate("compare_recorded_modeled", example="late-arrival")["result"]["rules"][0]
        self.assertEqual([r["observed_alerts"] for r in c["recorded_runs"]],[0,0,0])
        self.assertEqual([r["observed_alerts"] for r in c["trial_simulations"]],[None,None,None])
        self.assertEqual([r["prediction"] for r in c["trial_simulations"]],["LATE_ARRIVAL","MATCH","BELOW_THRESHOLD"])
        t = evaluate("inspect_evidence_timing", example="late-arrival")["result"]["rules"][0]
        self.assertEqual(t["recorded_runs"][0]["late"],["EV-01"])
        self.assertEqual(t["trial_simulations"][1]["matched"],["EV-01"])
        d = evaluate("review_diagnostics", example="late-arrival")["result"]["rules"][0]
        self.assertEqual(d["validation"]["verdict"],"RECOVERED_IN_REPLAY")

    def test_disabled_and_path_rejection(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            evaluate("replay_summary", case=_demo("late-arrival"))
        for key in ("../README.md", "C:/Users/test", "https://example.invalid"):
            with self.assertRaisesRegex(ValueError, "Unknown synthetic"):
                evaluate("replay_summary", example=key)
        for args in [{},{"example":"late-arrival","case":{}}]:
            with self.assertRaisesRegex(ValueError, "exactly one"):
                evaluate("replay_summary", **args)

    def test_operator_normalized_input_no_mutation(self):
        payload = _demo("late-arrival")
        payload.update(scope="synthetic",rule_id="primary")
        rel = copy.deepcopy(payload)
        rel["rule_id"] = "related"
        payload["related_rules"] = [rel]
        frozen = copy.deepcopy(payload)
        for op in VIEWS:
            result = evaluate(op, case=payload, allow_case_json=True)
            self.assertEqual(result["input_kind"],"operator-enabled-case")
            self.assertEqual(len(result["result"]["rules"]),2)
            self.assertFalse(result["operational_approval_granted"])
        self.assertEqual(payload,frozen)
        for patch_fields in [
            {"rows":"https://example.invalid/log"},
            {"rows":{"events":[]}},
            {"runs":"2026-01-01"},
            {"profile":"qradar"},
            {"records_path":"../../secret"},
            {"table_name":"secret"},
            {"mapping":{"time":"secret"}},
            {"run_mapping":{"at":"secret"}},
        ]:
            for nested in (False,True):
                bad=copy.deepcopy(payload)
                (bad["related_rules"][0] if nested else bad).update(patch_fields)
                with self.assertRaisesRegex(ValueError,"normalized generic"):
                    evaluate("replay_summary",case=bad,allow_case_json=True)

    def test_non_echo_errors(self):
        bad=_demo("late-arrival")
        bad["rows"][0]["time"]="TEST-DO-NOT-ECHO"
        with self.assertRaisesRegex(ValueError,"Invalid normalized case") as caught:
            evaluate("replay_summary",case=bad,allow_case_json=True)
        self.assertNotIn("TEST-DO-NOT-ECHO",str(caught.exception))

    def test_payload_and_real_output_limits(self):
        with self.assertRaisesRegex(ValueError,"4,000,000"):
            evaluate("replay_summary",case={"x":"z"*INPUT_LIMIT},allow_case_json=True)
        with self.assertRaisesRegex(ValueError,"output limits"):
            evaluate("inspect_evidence_timing",case=large_case(),allow_case_json=True)
        # A smaller view of the same authorized case still returns normally.
        self.assertEqual(evaluate("replay_summary",case=large_case(),allow_case_json=True)["result"]["rules"][0]["metrics"]["Events"],250)
        value = {"synthetic": "測試😀", "n": 1, "items": [False, None]}
        size = len(_compact(value))
        self.assertTrue(_fits(value, size))
        self.assertFalse(_fits(value, size - 1))
        with patch("mcp_server.OUTPUT_LIMIT", 10):
            with self.assertRaisesRegex(ValueError,"output limits"):
                evaluate("replay_summary",example="late-arrival")

    def test_core_pair_and_run_caps_unchanged(self):
        # Unique row IDs and strictly increasing executions make the core
        # event/run pair cap the actual rejection reason, not an earlier error.
        payload=large_case()
        base=datetime(2026,12,1,10,tzinfo=timezone.utc)
        payload["rows"]=[dict(payload["rows"][0],id=f"synthetic-{i}") for i in range(1001)]
        payload["runs"]=[{"at":(base+timedelta(seconds=i+1)).isoformat(),"end":(base+timedelta(seconds=i+1)).isoformat(),"status":"ok"} for i in range(250)]
        with self.assertRaisesRegex(ValueError,"250,000"):
            analyze(payload)
        with self.assertRaisesRegex(ValueError,"input limits"):
            evaluate("replay_summary",case=payload,allow_case_json=True)
        payload["rows"]=payload["rows"][:500]
        payload.update(rule_id="primary",scope="synthetic")
        rel=copy.deepcopy(payload)
        rel["rule_id"]="related"
        rel["rows"].append(dict(payload["rows"][0],id="extra-synthetic"))
        payload["related_rules"]=[rel]
        with self.assertRaisesRegex(ValueError,"all rules together"):
            analyze(payload)
        with self.assertRaisesRegex(ValueError,"input limits"):
            evaluate("replay_summary",case=payload,allow_case_json=True)
        payload=large_case()
        payload["runs"]=[{"at":(base+timedelta(seconds=i+1)).isoformat(),"end":(base+timedelta(seconds=i+1)).isoformat(),"status":"ok"} for i in range(501)]
        with self.assertRaises(ValueError):
            analyze(payload)
        with self.assertRaisesRegex(ValueError,"input limits"):
            evaluate("replay_summary",case=payload,allow_case_json=True)
