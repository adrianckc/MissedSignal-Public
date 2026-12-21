import unittest
from engine import analyze, PROFILES
from app import examples


class Replay(unittest.TestCase):
    def setUp(self):
        self.cases = list(examples()["cases"].values())
        self.c = self.cases[0]

    def first(self):
        return analyze(self.c)["runs"][0]["result"]

    def test_golden(self):
        self.assertEqual([analyze(c)["runs"][0]["result"] for c in self.cases],
                         ["LATE_ARRIVAL", "INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE",
                          "RUN_FAILED", "SUPPRESSED", "NO_TICKET", "ALERT_RECORDED",
                          "ALERT_RECORDED", "LATE_ARRIVAL", "LATE_ARRIVAL",
                          "LATE_ARRIVAL", "LATE_ARRIVAL", "LATE_ARRIVAL", "INSUFFICIENT_EVIDENCE",
                          "LATE_ARRIVAL", "NO_TICKET", "LATE_ARRIVAL"])
        self.assertEqual(analyze(self.c)["trial"][1]["result"], "MATCH")
        self.assertEqual(analyze(self.cases[2])["timeline"][0]["missing"], ["outcome"])

    def test_boundary(self):
        self.c["rows"][0]["time"] = "2026-12-01T18:00:00+08:00"
        self.assertEqual(self.first(), "BELOW_THRESHOLD")
        self.c["rows"][0]["time"] = self.c["rows"][0]["available"] = self.c["runs"][0]["at"]
        self.assertEqual(self.first(), "MATCH_WITHOUT_ALERT")

    def test_missing_coverage(self):
        self.c["complete"] = False
        self.assertEqual(self.first(), "INSUFFICIENT_EVIDENCE")

    def test_reorder(self):
        expected = analyze(self.c)["runs"]
        self.c["rows"].reverse()
        self.assertEqual(analyze(self.c)["runs"], expected)

    def test_duplicate(self):
        self.c["rows"] *= 2
        with self.assertRaises(ValueError):
            self.first()

    def test_no_timezone(self):
        self.c["rows"][0]["time"] = "2026-12-01T10:01:00"
        with self.assertRaises(ValueError):
            self.first()

    def test_profiles(self):
        for name, (time, ingest) in PROFILES.items():
            with self.subTest(name=name):
                self.c.update(profile=name, rows=[{time:1796119260000, ingest:1796119320,
                                                  "outcome":"success"}], estimate=False)
                self.assertEqual(self.first(), "INSUFFICIENT_EVIDENCE")
                self.c["estimate"] = True
                self.assertEqual(self.first(), "MATCH_WITHOUT_ALERT")

    def test_custom_nested(self):
        self.c.update(profile="custom", mapping={"time":"x.ts"}, rows='{"x":{"ts":1796119260},"outcome":"success","available":1796119320}')
        self.assertEqual(self.first(), "MATCH_WITHOUT_ALERT")

    def test_empty(self):
        self.c.update(complete=False, rows=[])
        self.assertEqual(self.first(), "INSUFFICIENT_EVIDENCE")

    def test_sigma(self):
        del self.c["match"]
        det = {"selection":{"outcome":"SUCCESS"}, "condition":"selection"}
        self.c["sigma"] = {"detection":det}
        self.assertEqual(self.first(), "LATE_ARRIVAL")
        for value in ("s*", ["success"], True):
            det["selection"]["outcome"] = value
            with self.assertRaises(ValueError):
                self.first()

    def test_repeat_hits(self):
        self.c["trial"] = 20
        self.assertEqual(analyze(self.c)["comparison"][1]["repeat_event_hits"], 1)

    def test_vendor_independent(self):
        baseline = analyze(self.c)
        for profile, (time, ingest) in PROFILES.items():
            with self.subTest(profile=profile):
                c = dict(self.c, profile=profile, rows=[
                    {time:r["time"], ingest:r["time"], "available":r["available"],
                     "outcome":r["outcome"], "id":r["id"]} for r in self.c["rows"]])
                for key in ("runs", "trial"):
                    self.assertEqual(analyze(c)[key], baseline[key])

    def test_delayed_execution(self):
        run = analyze(self.cases[7])["runs"][0]
        self.assertNotEqual(run["end"], run["at"])
        self.assertEqual(run["matched"], ["EN-08"])
        self.assertEqual(run["prediction"], "MATCH")

    def test_observations_do_not_replace_model(self):
        self.c["runs"][0].update(alerts=1, ticket=False)
        report = analyze(self.c)
        r = report["runs"][0]
        self.assertEqual((r["result"],r["prediction"]), ("NO_TICKET","LATE_ARRIVAL"))
        self.assertEqual([s["state"] for s in r["stages"]],
                         ["complete","checked","late","ok","below","recorded","absent"])
        self.assertEqual([s["state"] for s in report["trial"][0]["stages"][-2:]],
                         ["unmodeled","unmodeled"])

    def test_failure_cannot_pass_threshold(self):
        for status in ("failed", "suppressed", "unknown"):
            self.c["runs"][0]["status"] = status
            self.c["rows"][0]["available"] = self.c["rows"][0]["time"]
            run = analyze(self.c)["runs"][0]
            self.assertEqual(run["stages"][4]["state"], "not evaluated")

    def test_explanations_have_valid_references(self):
        for case in self.cases:
            report = analyze(case)
            refs = {x["id"] for x in report["timeline"]}
            for run in report["runs"] + report["trial"]:
                for stage in run["stages"]:
                    for group in stage["groups"]:
                        self.assertLessEqual(set(run[group]), refs)
