import copy
import json
import unittest
from unittest.mock import patch

from app import examples, explain, summarize
from diagnostics import shared_findings
from engine import analyze


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.cases = list(examples()["cases"].values())
        self.c = self.cases[0]
        self.multi = self.cases[14]

    def rule(self, case=None):
        return analyze(case or self.c)["diagnostics"]["rules"][0]

    def test_ranked_coexisting_factors(self):
        self.c["runs"][0]["status"] = "failed"
        self.c["rows"].append({"id":"M", "time":self.c["rows"][0]["time"]})
        self.c["complete"] = False
        result = self.rule()["findings"]
        self.assertEqual(result[0]["code"], "EXECUTION_FAILED")
        self.assertEqual([x["rank"] for x in result], list(range(1,len(result)+1)))
        self.assertTrue({"COVERAGE","LATE","FIELD_GAP"}.issubset({x["code"] for x in result}))
        self.assertNotIn("reproduced", [x["level"] for x in result])

    def test_evidence_conflict(self):
        items = self.rule(self.cases[15])["findings"]
        self.assertEqual([x["code"] for x in items], ["NO_TICKET","LATE"])
        self.assertEqual(items[1]["level"], "disputed")
        self.assertTrue(items[1]["against"])
        self.assertEqual(items[1]["event_ids"], ["EV-01"])

    def test_estimates_never_prove_recovery(self):
        row = self.c["rows"][0]
        row["ingested"] = row.pop("available")
        self.c["estimate"] = True
        r = self.rule()
        self.assertEqual(r["findings"][0]["level"], "indicator")
        self.assertEqual(r["validation"]["verdict"], "REVIEW")
        self.c["estimate"] = False
        self.assertEqual(self.rule()["findings"][0]["code"], "CLOCK")

    def test_clean_trial_and_control(self):
        r = self.rule()["validation"]
        self.assertEqual(r["verdict"], "RECOVERED_IN_REPLAY")
        self.assertEqual(r["recovered"], ["EV-01"])
        self.assertEqual(self.rule(self.cases[6])["findings"], [])
        del self.c["trial"]
        self.assertEqual(self.rule()["validation"]["verdict"], "NOT_RUN")

    def test_duplicate_and_loss(self):
        v = self.rule(self.cases[16])["validation"]
        self.assertEqual(v["verdict"], "REVIEW")
        self.assertEqual(v["repeated"], ["EV-01"])
        self.c.update(lookback=10, trial=5)
        v = self.rule()["validation"]
        self.assertEqual(v["verdict"], "REGRESSION")
        self.assertEqual(v["lost"], ["EV-01"])

    def test_partial_export(self):
        r = self.rule(self.cases[13])
        self.assertEqual(r["validation"]["verdict"], "REVIEW")
        self.assertTrue(any(f["code"] == "COVERAGE" for f in r["findings"]))

    def test_cross_siem(self):
        raw = copy.deepcopy(self.multi)
        result = analyze(raw)
        self.assertEqual(raw, self.multi)
        group = result["diagnostics"]
        self.assertEqual(len(group["shared"]), 1)
        common = group["shared"][0]
        self.assertEqual(common["dependency"], "identity-feed")
        self.assertEqual({x["rule"] for x in common["witnesses"]}, {"AZ-sign-in","QR-login"})
        self.assertEqual([x["profile"] for x in result["related_replays"]], ["sentinel","splunk"])
        self.assertEqual(group["rules"][2]["findings"][0]["code"], "NO_ALERT")
        raw["dependencies"]["ingest"] = "other"
        self.assertEqual(analyze(raw)["diagnostics"]["shared"], [])

    def test_guard_scope_and_ids(self):
        for field, bad in [("case_id","other"),("scope","other"),("scope",""),
                           ("rule_id","QR-login"),("rule_id",None)]:
            data = copy.deepcopy(self.multi)
            data["related_rules"][0][field] = bad
            with self.assertRaises(ValueError):
                analyze(data)

    def test_shared_delay_requires_reproduction(self):
        self.multi["complete"] = False
        self.assertFalse(analyze(self.multi)["diagnostics"]["shared"])

    def test_overlap_in_different_offsets(self):
        c = self.multi["related_rules"][0]
        c["runs"] = c["runs"].replace("T10:", "T18:").replace("Z", "+08:00")
        self.assertEqual(len(analyze(self.multi)["diagnostics"]["shared"]), 1)

    def test_no_transitive_grouping(self):
        rules = []
        for i in range(3):
            row = self.rule()
            row.update(id=str(i), dependencies={"ingest":"one"})
            row["findings"][0].update(start=f"2026-12-01T10:0{i}:00Z",
                                      end=f"2026-12-01T10:0{i+2}:00Z")
            rules.append(row)
        self.assertEqual([[x["rule"] for x in group["witnesses"]] for group in shared_findings(rules)],
                         [["0","1"],["1","2"]])
        rules[1]["findings"][0]["level"] = "disputed"
        self.assertEqual(shared_findings(rules), [])

    def test_same_logic_every_profile(self):
        from engine import PROFILES
        expected = self.rule()
        for profile, (time, ingest) in PROFILES.items():
            c = copy.deepcopy(self.c)
            c["profile"] = profile
            for row in c["rows"]:
                row[time] = row.pop("time")
                row[ingest] = row[time]
            self.assertEqual(self.rule(c), dict(expected,profile=profile))

    def test_evidence_integrity(self):
        for c in self.cases:
            merged = analyze(c)
            for r, report in zip(merged["diagnostics"]["rules"], [merged]+merged["related_replays"], strict=True):
                for f in r["findings"]:
                    run = report["runs"][f["run"]-1]
                    self.assertEqual(f["at"], run["at"])
                    self.assertTrue(set(f["event_ids"]) <= {e["id"] for e in report["timeline"]})

    @patch.dict("os.environ", {"SOC_LOCAL_MODEL":"demo"})
    @patch("app.httpx.Client")
    def test_private_values_excluded(self, local):
        post = local.return_value.__enter__.return_value.post
        post.return_value.raise_for_status.return_value.json.return_value = {
            "choices":[{"message":{"content":"offline"}}]}
        self.assertEqual(explain(self.multi), {"note":"offline"})
        request = json.dumps(post.call_args.kwargs)
        for private in ["LAB-015","LAB-A","identity-feed","QR-login","AR-11","AZ-12","SP-access","2026-"]:
            self.assertNotIn(private, request)
        self.assertIn("shared_patterns", request)
        self.assertIn("reproduced/LATE", request)

    @patch.dict("os.environ", {"SOC_LOCAL_MODEL":"demo"})
    @patch("app.httpx.Client")
    def test_summary_rejects_invented_findings(self, local):
        response = local.return_value.__enter__.return_value.post.return_value.raise_for_status.return_value
        for answer in ("disputed/LATE", "All incidents confirmed", "reproduced/LATE"):
            response.json.return_value = {"choices":[{"message":{"content":answer}}]}
            out = summarize(self.multi)
            self.assertEqual(out["selected"], answer == "reproduced/LATE")
            self.assertIn("Shared candidates: 1",out["note"])
            self.assertNotIn("disputed",out["note"])
            self.assertNotIn("confirmed",out["note"])
            self.assertEqual("Compare receipt" in out["note"], out["selected"])
