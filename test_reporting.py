"""Run without browsers or AI. Edge export and persistence are tested in smoke.py."""
import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import app, examples, review
from reporting import Options, html_report, ZH
from diagnostics import CATALOG
from corpus import scenarios, CLOCKS, encode, load
from benchmark import apply_version

HEAD = {"X-Local-Review":"1"}


class Reporting(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.case = examples()["cases"]["15 Shared dependency"]

    def export(self, kind="html", **options):
        return self.client.post("/reports/"+kind, headers=HEAD, json={"case":self.case,"options":options})

    def test_identifiers_excluded(self):
        sensitive = ["LAB-015","LAB-A","identity-feed","QR-login","AZ-sign-in","SP-access",
                     "AR-11","AZ-12","SP-13","qradar-jobs","QRadar export"]
        self.case["rows"]["events"][0]["raw"] = "user@example.invalid 203.0.113.9"
        for lang in ("en","zh-HK"):
            response = self.export(language=lang)
            self.assertEqual(response.status_code,200)
            self.assertIn("attachment", response.headers["content-disposition"])
            self.assertIn("no-store", response.headers["cache-control"])
            for marker in sensitive + ["user@example.invalid","203.0.113.9",review(self.case)["input_sha256"]]:
                self.assertNotIn(marker,response.text)
            self.assertIn("R01-E001",response.text)
            self.assertNotIn("<script",response.text)
            self.assertNotIn("https://",response.text)

    def test_hostile_identifiers_escaped(self):
        marker = '</code><script>alert("inert")</script>'
        self.case["rule_id"] = marker
        self.case["rows"]["events"][0]["id"] = marker
        self.case["rows"]["events"][0]["extra"] = "PRIVATE_RAW"
        doc = self.export(masked=False).text
        self.assertIn("&lt;script&gt;",doc)
        self.assertNotIn("<script",doc)
        self.assertNotIn("PRIVATE_RAW",doc)
        self.assertNotIn("inert",self.export().text)
        self.assertIn("Input SHA-256",doc)

    def test_audiences(self):
        en = self.export(audience="executive").text
        self.assertIn("Executive summary",en)
        self.assertNotIn("Evidence appendix",en)
        self.assertNotIn('id="compact"',en)
        zh = self.export(audience="technical",language="zh-HK",zone="HKT").text
        self.assertNotIn("管理層摘要",zh)
        self.assertIn("證據附錄",zh)
        self.assertIn("18:05:00",zh)
        self.assertIn("10:05:00",self.export().text)
        self.assertEqual(set(ZH),set(CATALOG))
        self.assertIn("R02 #1, R01 #1",zh)
        self.assertIn("重複命中次數增加",zh)

    def test_counterevidence_and_subsecond_order(self):
        self.case = examples()["cases"]["16 Counterevidence"]
        self.case["runs"][0]["at"] = "2026-12-01T10:05:00.123456Z"
        self.case["runs"][0]["alerts"] = 7
        doc = self.export(language="zh-HK",zone="HKT").text
        self.assertIn("已有 7 則告警紀錄",doc)
        self.assertIn("毋須開立工單",doc)
        self.assertIn("18:05:00.123456",doc)

    def test_untrusted_profile_and_missing_field_stay_private(self):
        self.case = examples()["cases"]["01 Late arrival"]
        self.case.update(profile="PRIVATE-GATEWAY", mapping={"time":"time"}, match={"PRIVATE-FIELD":"value"})
        self.case.pop("trial")
        doc = self.export().text
        self.assertIn("custom",doc)
        self.assertNotIn("PRIVATE",doc)
        self.assertIn("Required fields missing",doc)
        self.assertNotIn("Recovered / lost / repeated",doc)
        self.assertIn("Not Run",doc)

    def test_unknown_options_and_origin(self):
        self.assertEqual(self.export("csv").status_code,404)
        self.assertEqual(self.export(language="unknown").status_code,422)
        self.assertEqual(self.export(masked="false").status_code,422)
        self.assertEqual(self.client.post("/reports/html",json={}).status_code,403)

    def test_profiles(self):
        sample = next(scenarios())
        for profile in CLOCKS:
            case = apply_version(encode(sample["case"],profile),load("rules.json")["candidate"])
            for lang in ("en","zh-HK"):
                doc = html_report(review(case),Options(language=lang))
                self.assertIn(profile,doc)
                self.assertNotIn(sample["id"],doc)

    def test_paired_benchmark_reports(self):
        rules = load("rules.json")
        for sample in scenarios():
            for profile in CLOCKS:
                case = dict(encode(sample["case"],profile), scope="synthetic")
                report = review(dict(apply_version(case,rules["baseline"]),
                                     related_rules=[apply_version(case,rules["candidate"])]))
                for lang in ("en","zh-HK"):
                    with self.subTest(case=sample["id"],profile=profile,language=lang):
                        doc = html_report(report,Options(language=lang))
                        for key in (sample["id"],report["input_sha256"],rules["baseline"]["name"],
                                    rules["candidate"]["name"],"<script"):
                            self.assertNotIn(key,doc)
                        for key in (profile,"R01","R02"):
                            self.assertIn(key,doc)
                        self.assertEqual(doc.count('class="card"'),
                                         sum(len(r["findings"]) for r in report["diagnostics"]["rules"]))

    def test_all_scenarios(self):
        for c in examples()["cases"].values():
            report = review(c)
            for lang in ("en","zh-HK"):
                doc = html_report(report, Options(language=lang))
                self.assertEqual(doc.count("<article "),3)
                self.assertEqual(doc.count('class="card"'),
                                 sum(len(r["findings"]) for r in report["diagnostics"]["rules"]))

    @patch("app.model_response")
    def test_offline_by_default(self, model):
        for setting in ("","configured"):
            with patch.dict("os.environ", {"SOC_LOCAL_MODEL":setting}):
                reply=self.export()
                self.assertEqual(reply.status_code,200)
                self.assertEqual(reply.headers["X-Report-AI"],"off")
        self.assertEqual(self.export(audience="technical",local_ai=True).status_code,422)
        model.assert_not_called()

    @patch("app.model_response")
    def test_ai_whitelist(self, model):
        model.return_value=("INVENTED_SECRET",{})
        reply=self.export(local_ai=True)
        self.assertNotIn("INVENTED_SECRET",reply.text)
        self.assertEqual(reply.headers["X-Report-AI"],"no-selection")
        model.return_value=("recorded/EXECUTION_FAILED",{})
        self.assertIn("Optional AI priority",self.export(local_ai=True).text)
        self.assertIn("本機 AI 建議",self.export(language="zh-HK",local_ai=True).text)

    @patch.dict("os.environ", {"SOC_LOCAL_MODEL":"test","SOC_LOCAL_PORT":"14567"})
    @patch("app.httpx.Client")
    def test_model_sees_only_aggregate_data(self, model):
        post=model.return_value.__enter__.return_value.post
        post.return_value.raise_for_status.return_value.json.return_value={
            "choices":[{"message":{"content":"reproduced/LATE"}}]}
        self.case["rows"]["events"][0]["ignored"] = "never-disclose"
        reply=self.export(local_ai=True)
        self.assertEqual(reply.headers["X-Report-AI"],"included")
        self.assertEqual(post.call_args.args[0],"http://127.0.0.1:14567/v1/chat/completions")
        prompt=json.dumps(post.call_args.kwargs)
        for marker in ("LAB-015","identity-feed","never-disclose","AR-11","QR-login","2026-12-01"):
            self.assertNotIn(marker,prompt)
        self.assertIn("reproduced/LATE",prompt)

    @patch.dict("os.environ", {"SOC_LOCAL_MODEL":"test","SOC_LOCAL_PORT":"-1"})
    def test_unavailable_ai_keeps_report_usable(self):
        reply=self.export(local_ai=True)
        self.assertEqual(reply.status_code,200)
        self.assertEqual(reply.headers["X-Report-AI"],"unavailable")
        self.assertIn("Executive summary",reply.text)
        self.assertNotIn("Optional AI priority",reply.text)

    @patch("app.pdf_report",side_effect=ImportError("PRIVATE_PATH"))
    def test_missing_renderer(self, renderer):
        reply=self.export("pdf")
        self.assertEqual(reply.status_code,503)
        self.assertNotIn("PRIVATE_PATH",reply.text)
        self.assertEqual(self.export().status_code,200)
