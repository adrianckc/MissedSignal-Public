"""Rule workbench, masking, model boundary and printable file checks."""

from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from engine import RELEASE
from rule_report import ACTIONS
from rulebook import load_package, DEMO

HEAD = {"X-Local-Review": "1"}
SAMPLES = Path(__file__).resolve().parent / "samples" / "rules"


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links = set(), []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.add(fields["id"])
        if tag == "a":
            self.links.append(fields["href"])


class RulesApi(TestCase):
    def setUp(self):
        self.c = TestClient(app)
        self.pack = load_package(DEMO).model_dump(mode="json")

    def post(self, path, **body):
        return self.c.post("/rules/" + path, json=body, headers=HEAD)

    def report(self, lang="en", audience="full", *, kind="html", number=3, **extra):
        return self.post(
            "report/" + kind,
            package=self.pack,
            candidate=number,
            options=dict(language=lang, audience=audience, zone="HKT", **extra),
        )

    def test_guard_and_schema(self):
        self.assertEqual(self.c.post("/rules/review", json={}).status_code, 403)
        self.assertEqual(
            self.c.post(
                "/rules/review",
                headers={**HEAD, "origin": "https://example.invalid"},
                json={"package": self.pack},
            ).status_code,
            403,
        )
        self.assertIn("suite", self.c.get("/rules/schema").json()["properties"])
        self.assertEqual(self.report(kind="other").status_code, 422)
        self.assertEqual(self.report(masked=False).status_code, 422)
        self.assertEqual(self.report(audience="technical", local_ai=True).status_code, 422)
        self.assertEqual(self.report("fr").status_code, 422)

    def test_open_drilldown_and_stateless_review(self):
        data = self.c.get("/rules/demo").json()
        self.assertEqual(data["package"], self.pack)
        imported = self.post("open", text=json.dumps(self.pack)).raise_for_status().json()
        self.assertEqual(data, imported)
        reopened = self.post("review", package=self.pack)
        self.assertEqual(data["result"], reopened.json())
        self.assertEqual(reopened.headers["cache-control"], "no-store")
        row = next(
            x
            for x in imported["result"]["rows"]
            if x["change"] == "improved" and x["profile"] == "sentinel"
        )
        trace = self.post("replay", package=self.pack, index=row["index"]).json()
        report = self.c.post("/analyze", headers=HEAD, json=trace).raise_for_status().json()
        self.assertEqual(report["profile"], "sentinel")
        self.assertEqual(report["runs"][0]["prediction"], "MATCH")
        self.assertNotEqual(report["related_replays"][0]["runs"][0]["prediction"], "MATCH")
        self.assertEqual(self.post("replay", package=self.pack, index=-1).status_code, 422)
        self.assertEqual(self.post("replay", package=self.pack, index=84).status_code, 422)

    def test_handoff_preserves_real_evidence_boundary(self):
        for number, tag in [(1, "T1110.001"), (2, "T1110.001"), (3, "T1110")]:
            self.assertEqual(
                self.post("portfolio", package=self.pack, candidate=number, technique=tag).status_code, 422
            )
        plan = self.post("portfolio", package=self.pack, technique="T1110.001").raise_for_status().json()
        self.assertEqual(len(plan["rules"]), 12)
        r = self.c.post("/coverage/check", headers=HEAD, json=plan).raise_for_status().json()
        self.assertEqual(r["summary"]["tests"], 84)
        self.assertEqual(r["summary"]["states"]["inconclusive"], 12)
        self.assertEqual(r["summary"]["states"]["verified"], 0)
        for c in r["cells"]:
            self.assertEqual(
                c["checks"],
                dict(
                    positive="pass", negative="pass", execution="pass", telemetry="pass", delivery="unknown"
                ),
            )

    def test_local_draft_and_review_errors_leave_the_package_unchanged(self):
        out = self.post("draft", package=self.pack, restore=1, actor="Analyst", note="Draft")
        draft = out.raise_for_status().json()["package"]
        self.assertEqual(len(draft["revisions"]), 4)
        for action in ("approve", "retire"):
            self.assertEqual(
                self.post("move", package=draft, actor="B", note="Skip review", action=action).status_code,
                422,
            )
        submit = self.post("move", package=draft, actor="Analyst", note="Test", action="submit").json()[
            "package"
        ]
        passed = self.post(
            "move", package=submit, actor="Reviewer", note="Verified", action="approve"
        ).json()
        self.assertEqual(passed["result"]["active"], 4)
        self.assertEqual(self.c.get("/rules/demo").json()["package"], self.pack)

    def test_malformed_input_errors_do_not_include_source(self):
        bad = deepcopy(self.pack)
        bad["revisions"][0]["source"] = "secret TEXT"
        for res in (
            self.post("review", package=bad),
            self.post("open", text='{"a":2,"a":"secret TEXT"}'),
            self.post(
                "draft",
                suite=bad["suite"],
                settings={"lookback": 1, "threshold": 1, "source": "secret TEXT: ["},
                actor="B",
                note="test",
            ),
        ):
            self.assertEqual(res.status_code, 422)
            self.assertNotIn("secret TEXT", res.text)

    def test_masking_scope_languages_and_links(self):
        self.pack["revisions"][1]["steps"][-1]["note"] = "<script>PRIVATE_NOTE</script>"
        for lang in ("en", "zh-HK"):
            for audience in ("full", "executive", "technical"):
                response = self.report(lang, audience)
                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    f"rules-{lang}-{audience}-masked.html", response.headers["Content-Disposition"]
                )
                self.assertEqual(response.headers["X-Report-AI"], "off")
                body = response.text
                self.assertIn(f'lang="{lang}"', body)
                self.assertIn("R2 → R3", body)
                self.assertIn("Local review" if lang == "en" else "本機覆核", body)
                self.assertIn("84", body)
                for private in (
                    "b5e9508e",
                    "6d2d8154",
                    "Lab reviewer",
                    "Lab engineer",
                    "S7-3-300",
                    "PRIVATE_NOTE",
                    "authorized_test",
                    "<script",
                    "Synthetic authentication",
                    "Repeated sign-in failures",
                    "2026-12-01T10:15",
                    "Training lab",
                ):
                    self.assertNotIn(private, body)
                self.assertEqual("QRadar" in body, audience != "executive")
                self.assertEqual(
                    ("Review priorities" if lang == "en" else "覆核重點") in body, audience != "technical"
                )
                anchors = Anchors()
                anchors.feed(body)
                self.assertTrue(anchors.links)
                self.assertEqual(set(anchors.links), {"#" + key for key in anchors.ids})

    @patch.dict("os.environ", {"SOC_LOCAL_MODEL": "test", "SOC_LOCAL_PORT": "12099"})
    @patch("app.httpx.Client")
    def test_model_sees_only_fixed_counts_and_exact_selection(self, model):
        self.post("review", package=self.pack)
        off = self.report(number=2)
        model.assert_not_called()
        post = model.return_value.__enter__.return_value.post

        def answer(value):
            post.return_value.raise_for_status.return_value.json.return_value = {
                "choices": [{"message": {"content": value}}]
            }
            return self.report("zh-HK", local_ai=True, number=2)

        doc = answer("negative")
        self.assertEqual(doc.headers["X-Report-AI"], "included")
        self.assertIn("本機 AI 選項 · " + ACTIONS["negative"][1], doc.text)
        self.assertIn("Blocked", off.text)
        self.assertIn("未通過", doc.text)
        self.assertEqual(post.call_args.args[0], "http://127.0.0.1:12099/v1/chat/completions")
        prompt = post.call_args.kwargs["json"]["messages"][0]["content"]
        facts = json.loads(prompt[prompt.index("{") :])
        self.assertEqual(facts, {"negative": 24, "regression": 24, "handoff": 1})
        for marker in ("S7-", "Lab reviewer", "2026", "qradar", "b5e9508e", "approved", "exercise"):
            self.assertNotIn(marker, prompt)
        for invalid in ("metadata", "<script>PRIVATE</script>", "negative."):
            res = answer(invalid)
            self.assertEqual(res.headers["X-Report-AI"], "no-selection")
            self.assertNotIn("PRIVATE", res.text)
        self.assertEqual(answer("").headers["X-Report-AI"], "unavailable")

    @patch.dict("os.environ", {"SOC_LOCAL_MODEL": ""})
    @patch("app.httpx.Client")
    def test_model_unavailable_and_pdf_fallback(self, model):
        html = self.report(local_ai=True)
        self.assertEqual(html.status_code, 200)
        self.assertEqual(html.headers["X-Report-AI"], "unavailable")
        model.assert_not_called()
        with patch("app.pdf_report", side_effect=RuntimeError("PRIVATE_PATH")):
            response = self.report(kind="pdf")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("PRIVATE_PATH", response.text)

    def test_synthetic_examples_match_the_dashboard(self):
        def normalize(text):
            return re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d HKT", "GENERATED", text)

        for lang in ("en", "zh-HK"):
            sample = SAMPLES / f"MissedSignal-v08-rules-{lang}.html"
            original = sample.read_text(encoding="utf8")
            self.assertIn(" / v0.8.0</span>", original)
            expected = original.replace(" / v0.8.0</span>", f" / v{RELEASE}</span>")
            self.assertEqual(normalize(expected), normalize(self.report(lang).text))
        self.assertEqual(json.loads((SAMPLES / "training.json").read_text(encoding="utf8")), self.pack)
