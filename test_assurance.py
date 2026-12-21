"""Independent controls for portfolio scoring, masking and the local report boundary."""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import app
from assurance import assess, Portfolio, CATALOG, PROFILES_ORDER
from corpus import encode
from coverage_demo import demo_plan
from coverage_report import ACTIONS
from engine import PROFILES, RELEASE

HEAD = {"X-Local-Review":"1"}
SAMPLES = Path(__file__).resolve().parent/"samples"/"coverage"


def control(incident, profile="generic", rid="rule-A"):
    rows = [dict(id=f"private-event-{i}",time=f"2026-12-10T10:0{i}:00Z",
                 ingested=f"2026-12-10T10:0{i}:02Z",available=f"2026-12-10T10:0{i}:05Z",
                 result="blocked") for i in range(1,3 if incident else 2)]
    case = dict(case_id="case-positive" if incident else "case-negative",rule_id=rid,source="secret-source",
                match={"result":"blocked"},threshold=2,complete=True,rows=rows,
                runs=[dict(at="2026-12-10T10:05:00Z",end="2026-12-10T10:05:00Z",status="ok",
                           alerts=int(incident))])
    return dict(label="incident" if incident else "benign",case=encode(case,profile))


def portfolio(profile="generic", rid="rule-A"):
    return dict(version=1,scope=[dict(technique="T1110.001",profiles=[profile])],
                rules=[dict(technique="T1110.001",profile=profile,id=rid,
                            tests=[control(True,profile,rid),control(False,profile,rid)])])


def run(plan):
    return assess(Portfolio.model_validate(plan))


class AssuranceTests(unittest.TestCase):
    def setUp(self):
        self.plan = portfolio()
        self.rule = self.plan["rules"][0]
        self.pos, self.neg = [t["case"] for t in self.rule["tests"]]

    def test_reference_catalog(self):
        self.assertEqual(CATALOG["version"],"20.1")
        self.assertEqual(len(CATALOG["tactics"]),15)
        techniques=CATALOG["techniques"]
        self.assertEqual(len(techniques),706)
        self.assertEqual(sum("." in k for k in techniques),479)
        for k,v in techniques.items():
            self.assertRegex(k,r"^T[0-9]{4}(\.[0-9]{3})?$")
            self.assertIn(k.split(".")[0],techniques)
            self.assertTrue(v["tactics"] and set(v["tactics"])<=CATALOG["tactics"].keys())

    def test_same_controls_on_all_profiles(self):
        self.assertEqual(set(PROFILES_ORDER),set(PROFILES)|{"custom"})
        for profile in PROFILES_ORDER:
            with self.subTest(profile=profile):
                raw=portfolio(profile)
                before=deepcopy(raw)
                result=run(raw)
                self.assertEqual(raw,before)
                self.assertEqual(result["cells"][0]["state"],"verified")
                self.assertEqual(result["summary"]["health"],100)
                self.assertEqual(result["queue"],[])
                self.assertEqual(result["profiles"][profile],result["summary"])

    def test_denominator_excludes_outside_scope_and_no_parent_credit(self):
        self.plan["scope"].extend([dict(technique="T1110",profiles=["generic"]),
                                   dict(technique="T1078.004",profiles=["splunk","sentinel"])])
        summary=run(self.plan)["summary"]
        self.assertEqual(summary["targets"],4)
        self.assertEqual(summary["states"]["verified"],1)
        self.assertEqual(summary["states"]["unmapped"],3)
        self.assertEqual(summary["health"],25)
        self.assertEqual((summary["passed"],summary["unknown"]),(5,15))

    def test_no_evidence_is_not_a_failed_test(self):
        self.rule["tests"]=[]
        self.plan["scope"][0]["profiles"].append("qradar")
        result=run(self.plan)
        self.assertEqual([c["state"] for c in result["cells"]],["untested","unmapped"])
        self.assertEqual(result["summary"]["unknown"],10)
        self.assertEqual(result["summary"]["failed"],0)
        self.assertIsNone(result["summary"]["health"])

    def test_starter_portfolio(self):
        plan = json.loads((SAMPLES/"starter.json").read_text(encoding="utf8"))
        s = run(plan)["summary"]
        self.assertEqual((s["mapped"],s["tested"],s["targets"]),(3,2,4))
        self.assertEqual((s["passed"],s["required"],s["health"]),(8,20,40.0))
        self.assertEqual(s["states"],dict(verified=1,failed=1,untested=1,unmapped=1,inconclusive=0))

    def test_profile_without_matches_can_supply_a_visible_control(self):
        self.neg["rows"][0]["result"]="allowed"
        self.assertEqual(run(self.plan)["cells"][0]["checks"]["negative"],"pass")

    def test_combined_replay_budget(self):
        # Both controls fit separately. Together their event/run pair count exceeds the budget.
        from datetime import datetime,timedelta,timezone
        start = datetime(2026,12,10,10,5,tzinfo=timezone.utc)
        for i,case in enumerate((self.pos,self.neg)):
            case["rows"]=[dict(case["rows"][0],id=f"{i}-{n}") for n in range(251)]
            case["runs"]=[dict(case["runs"][0],at=(start+timedelta(seconds=n)).isoformat()) for n in range(500)]
        with self.assertRaisesRegex(ValueError,"250,000"):
            run(self.plan)

    def test_multiple_rules_cannot_pool_one_sided_controls(self):
        other=portfolio(rid="rule-B")["rules"][0]
        self.rule["tests"].pop()
        other["tests"].pop(0)
        self.plan["rules"].append(other)
        result=run(self.plan)
        self.assertEqual(result["summary"]["targets"],1)
        c=result["cells"][0]
        self.assertEqual(c["state"],"inconclusive")
        self.assertEqual(c["checks"]["positive"],"unknown")
        self.assertEqual(c["checks"]["negative"],"unknown")
        self.assertIn("pair",c["actions"])

    def test_a_passing_sibling_cannot_mask_a_failure(self):
        other=portfolio(rid="rule-B")["rules"][0]
        self.plan["rules"].append(other)
        self.pos["runs"][0]["alerts"]=0
        c=run(self.plan)["cells"][0]
        self.assertEqual(c["checks"]["positive"],"pass")
        self.assertEqual(c["checks"]["delivery"],"fail")
        self.assertEqual(c["state"],"failed")
        self.assertEqual(c["actions"],["mismatch"])

    def test_missed_incident_and_alert_conflict_remain_separate(self):
        self.pos["rows"][1]["available"]="2026-12-10T10:10:00Z"
        c=run(self.plan)["cells"][0]
        self.assertEqual(c["checks"]["positive"],"fail")
        self.assertEqual(c["checks"]["delivery"],"fail")
        self.assertEqual(c["rules"][0]["tests"][0]["outcome"],"FN")
        self.assertEqual(c["actions"],["late","mismatch"])
        self.pos["runs"][0]["alerts"]=0
        self.assertEqual(run(self.plan)["cells"][0]["checks"]["delivery"],"unknown")

    def test_benign_match_requires_noise_review(self):
        self.neg["rows"].append(dict(self.neg["rows"][0],id="distinct-row"))
        self.neg["runs"][0]["alerts"]=1
        c=run(self.plan)["cells"][0]
        self.assertEqual(c["actions"],["noise"])
        self.assertEqual(c["checks"]["negative"],"fail")
        self.assertEqual(c["checks"]["delivery"],"pass")

    def test_unusable_evidence_cannot_prove_a_negative(self):
        for variant in ("partial","missing","unknown","empty","outside","only_late","unseen_other"):
            with self.subTest(variant=variant):
                plan=deepcopy(self.plan)
                case=plan["rules"][0]["tests"][1]["case"]
                row=case["rows"][0]
                if variant=="partial": case["complete"]=False
                if variant=="missing": row.pop("result")
                if variant=="unknown": row.pop("available")
                if variant=="empty": case["rows"]=[]
                if variant=="outside": row["time"]="2026-12-10T09:59:59Z"
                if variant=="only_late": row["available"]="2026-12-10T10:06:00Z"
                if variant=="unseen_other":
                    row["result"]="ok"
                    row.pop("available")
                c=run(plan)["cells"][0]
                self.assertEqual(c["checks"]["negative"],"unknown")
                self.assertNotEqual(c["state"],"verified")

    def test_estimates_and_unverified_execution(self):
        for t in self.rule["tests"]:
            t["case"]["estimate"]=True
            t["case"]["rows"][0].pop("available")
        c=run(self.plan)["cells"][0]
        self.assertEqual(c["checks"]["telemetry"],"unknown")
        self.assertEqual(c["state"],"inconclusive")
        for status,want in (("unknown","inconclusive"),("suppressed","inconclusive"),("failed","failed")):
            self.pos["runs"][0]["status"]=status
            self.assertEqual(run(self.plan)["cells"][0]["state"],want)

    def test_unknown_alerts_are_not_zero(self):
        self.neg["runs"][0].pop("alerts")
        r=run(self.plan)
        self.assertEqual(r["cells"][0]["checks"]["delivery"],"unknown")
        self.assertEqual(r["summary"]["health"],80)
        self.assertEqual(r["summary"]["states"]["inconclusive"],1)

    def test_scope_invalid_and_unknown_ids(self):
        for change in ({"scope":[]},{"version":True},{"version":1.0},{"version":2},
                       {"scope":self.plan["scope"]*2},{"rules":self.plan["rules"]*2},
                       {"scope":[dict(technique="T9999.999",profiles=["qradar"])]},
                       {"scope":[dict(technique="T1110",profiles=["generic"])]},
                       {"scope":[dict(technique="T1110.001",profiles=["generic","generic"])]},
                       {"scope":[dict(technique="T1110.001",profiles=["unknown"])]}):
            with self.subTest(field=list(change)),self.assertRaises(ValidationError):
                run(dict(self.plan,**change))

    def test_cross_rule_and_duplicate_evidence_rejected(self):
        for replacement in (dict(profile="splunk"),dict(rule_id="OTHER"),dict(threshold=3),
                            dict(lookback=10),dict(match={"result":"ok"}),dict(case_id=self.pos["case_id"]),
                            dict(rows=self.pos["rows"]),dict(related_rules=[self.pos])):
            with self.subTest(field=list(replacement)),self.assertRaises(ValueError):
                plan=deepcopy(self.plan)
                plan["rules"][0]["tests"][1]["case"].update(replacement)
                run(plan)

    def test_independent_labels_do_not_change_predictions(self):
        first=run(self.plan)["cells"][0]["rules"][0]["tests"][0]
        self.rule["tests"][0]["label"]="benign"
        second=run(self.plan)["cells"][0]["rules"][0]["tests"][0]
        self.assertEqual(first["predictions"],second["predictions"])
        self.assertEqual((first["outcome"],second["outcome"]),("TP","FP"))

    def test_scope_priority_and_fixed_demo(self):
        r=run(demo_plan())
        s=r["summary"]
        self.assertEqual((s["targets"],s["mapped"],s["tested"],s["tests"]),(92,80,71,139))
        self.assertEqual(s["states"],dict(verified=48,failed=12,inconclusive=11,untested=9,unmapped=12))
        self.assertEqual((s["passed"],s["failed"],s["unknown"],s["health"]),(300,12,148,65.2))
        self.assertEqual(s["required"],sum(x["required"] for x in r["profiles"].values()))
        work=[r["cells"][i] for i in r["queue"]]
        self.assertEqual(len(work),44)
        self.assertEqual([c["priority"] for c in work],sorted(c["priority"] for c in work))
        self.assertEqual(work[0]["actions"][0],"late")
        self.assertTrue(all(c["actions"] and set(c["actions"])<=ACTIONS.keys() for c in work))


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links = [], []

    def handle_starttag(self, tag, attrs):
        for key,value in attrs:
            if key=="id":
                self.ids.append(value)
            if key=="href":
                self.links.append(value)


class CoverageApiTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
        self.plan=portfolio()

    def report(self,kind="html",**options):
        return self.client.post("/coverage/report/"+kind,headers=HEAD,
                                json={"portfolio":self.plan,"options":options})

    def test_catalog_and_guard(self):
        catalog=self.client.get("/coverage/catalog").json()
        self.assertEqual(catalog["version"],"20.1")
        self.assertIn("The MITRE Corporation",catalog["license"])
        self.assertEqual(self.client.get("/coverage/schema").json()["title"],"Portfolio")
        self.assertEqual(self.client.post("/coverage/check",json=self.plan).status_code,403)
        self.assertEqual(self.client.post("/coverage/layer",json=self.plan,headers={
            **HEAD,"Origin":"https://elsewhere.invalid"}).status_code,403)
        self.assertEqual(self.report("csv").status_code,404)
        self.assertEqual(self.report(masked=False).status_code,422)
        self.assertEqual(self.report(audience="technical",local_ai=True).status_code,422)

    def test_masked_output_and_model_is_off_by_default(self):
        self.plan=portfolio(rid="private-rule-name")
        with patch.dict("os.environ",{"SOC_LOCAL_MODEL":"configured"}),patch("app.local_answer") as model:
            report=self.report()
            score=self.client.post("/coverage/check",headers=HEAD,json=self.plan)
            layer=self.client.post("/coverage/layer",headers=HEAD,json=self.plan)
            model.assert_not_called()
        for r in (report,score,layer):
            self.assertEqual(r.status_code,200)
            self.assertIn("no-store",r.headers["cache-control"])
            for marker in ["private-rule-name","secret-source","case-positive","case-negative",
                           "private-event-","2026-12-10T10:","blocked"]:
                self.assertNotIn(marker,r.text)
        self.assertNotIn("<script",report.text)
        self.assertNotIn("Synthetic exercise",report.text)
        self.assertEqual(report.headers["X-Report-AI"],"off")

    def test_bilingual_sections_and_links(self):
        self.plan=self.client.get("/coverage/demo").json()
        for lang,sections in (("en",["Detection coverage","Coverage matrix","Engineering review","Recommended actions"]),
                              ("zh-HK",["偵測覆蓋分析","覆蓋矩陣","工程覆核清單","建議跟進行動"])):
            for audience in ("full","executive","technical"):
                response=self.report(language=lang,audience=audience,zone="HKT")
                self.assertEqual(response.status_code,200)
                doc=response.text
                self.assertIn("HKT",doc)
                self.assertIn("MITRE Corporation",doc)
                self.assertIn(lang,response.headers["Content-Disposition"])
                self.assertNotIn("LAB-01",doc)
                self.assertEqual(doc.count("<article "),doc.count("</article>"))
                self.assertEqual("<h1>"+sections[0]+"</h1>" in doc,audience!="technical")
                for heading in sections[1:]:
                    self.assertEqual(heading in doc,audience!="executive")
                anchors=Anchors()
                anchors.feed(doc)
                self.assertEqual(len(anchors.ids),len(set(anchors.ids)))
                self.assertTrue(all(x.startswith("#") and x[1:] in anchors.ids for x in anchors.links))
                self.assertEqual(sum(x.startswith("#review-") for x in anchors.links),
                                 0 if audience=="executive" else 44)

    def test_export_samples_match_current_demo(self):
        self.plan=demo_plan()
        # The published v0.7 examples retain their original release label and print time.
        def normalized(text):
            return re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d HKT","REPORT TIME",text)
        for lang in ("en","zh-HK"):
            doc=(SAMPLES/f"MissedSignal-v07-coverage-{lang}.html").read_text(encoding="utf8")
            self.assertIn(" / v0.7.0</span>",doc)
            expected=doc.replace(" / v0.7.0</span>",f" / v{RELEASE}</span>")
            self.assertEqual(normalized(expected),normalized(self.report(language=lang,zone="HKT").text))
            layer=(SAMPLES/f"MissedSignal-v07-layer-{lang}.json").read_text(encoding="utf8")
            exported=self.client.post("/coverage/layer?language="+lang,headers=HEAD,json=self.plan)
            self.assertEqual(json.loads(layer),exported.json())

    def test_renderer_failure_not_exposed(self):
        with patch("app.pdf_report",side_effect=RuntimeError("PRIVATE_PATH")):
            response=self.report("pdf")
            self.assertEqual(response.status_code,503)
            self.assertNotIn("PRIVATE_PATH",response.text)
            self.assertEqual(self.report().status_code,200)

    @patch.dict("os.environ",{"SOC_LOCAL_MODEL":"test","SOC_LOCAL_PORT":"14001"})
    @patch("app.httpx.Client")
    def test_optional_priority_uses_only_fixed_actions_and_counts(self,http):
        self.plan=demo_plan()
        post=http.return_value.__enter__.return_value.post
        post.return_value.raise_for_status.return_value.json.return_value={
            "choices":[{"message":{"content":"late"}}]}
        reply=self.report(language="zh-HK",local_ai=True)
        self.assertEqual(reply.headers["X-Report-AI"],"included")
        self.assertIn("本機 AI 建議",reply.text)
        self.assertEqual(post.call_args.args[0],"http://127.0.0.1:14001/v1/chat/completions")
        self.assertFalse(http.call_args.kwargs["follow_redirects"])
        self.assertFalse(http.call_args.kwargs["trust_env"])
        prompt=post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn('"late": 4',prompt)
        for marker in ("LAB-","sentinel","qradar","T1110","routine maintenance","2026-12-01"):
            self.assertNotIn(marker,prompt)
        post.return_value.raise_for_status.return_value.json.return_value={
            "choices":[{"message":{"content":"MODEL_INVENTION"}}]}
        reply=self.report(local_ai=True)
        self.assertNotIn("MODEL_INVENTION",reply.text)
        self.assertEqual(reply.headers["X-Report-AI"],"no-selection")

    @patch.dict("os.environ",{"SOC_LOCAL_MODEL":""})
    def test_disabled_ai_preserves_export_and_scores(self):
        self.plan=demo_plan()
        response=self.report(local_ai=True)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers["X-Report-AI"],"unavailable")
        self.assertIn("65.2",response.text)

    def test_layer_scope_and_unknown_scores(self):
        self.plan["scope"].extend([dict(technique="T1110",profiles=["generic"]),
                                   dict(technique="T1078.004",profiles=["qradar"])])
        raw=self.client.post("/coverage/layer",headers=HEAD,json=self.plan).json()
        self.assertEqual(raw["domain"],"enterprise-attack")
        self.assertEqual(raw["versions"],{"layer":"4.5","navigator":"5.3.2","attack":"20"})
        entries={t["techniqueID"]:t for t in raw["techniques"]}
        self.assertEqual(len(entries),3)
        self.assertEqual(entries["T1110.001"]["score"],100)
        self.assertNotIn("score",entries["T1110"])
        self.assertNotIn("score",entries["T1078.004"])
        self.assertEqual(len(raw["legendItems"]),5)
        self.assertIn("MITRE Corporation",raw["metadata"][1]["value"])
        filtered=self.client.post("/coverage/layer?profile=qradar&language=zh-HK",headers=HEAD,
                                  json=self.plan).json()
        self.assertEqual(len(filtered["techniques"]),1)
        self.assertIn("未對應",filtered["techniques"][0]["comment"])
        self.assertEqual(self.client.post("/coverage/layer?profile=splunk",headers=HEAD,
                                          json=self.plan).status_code,422)
