"""Monthly API, local model boundary, CLI and reproducible masked documents."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app
from engine import RELEASE
from monthly import main
from test_rules_api import Anchors
from trend_demo import starter_history
from trend_labels import catalog
from trend_evidence import History
from trends import CAUSE_ORDER

SAMPLES = Path(__file__).resolve().parent / "samples" / "trends"
HEADER = {"X-Local-Review": "1"}


def local_history():
    data = starter_history().model_dump()
    data["scope"] = "Private review"
    for record in data["records"]:
        name = record["rule"] + "-confidential"
        record["rule"] = name
        record["case"].update(
            rule_id=name,
            scope=data["scope"],
            source="source-sensitive",
            dependencies={"parser": "private-parser"},
        )
    return data


class TrendsApi(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.history = local_history()

    def post(self, url, **payload):
        return self.client.post("/trends/" + url, json={"history": self.history, **payload}, headers=HEADER)

    def report(self, language="en", audience="full", kind="html", **options):
        return self.post("report/" + kind, options=dict(language=language, audience=audience, **options))

    def test_local_guard_schema_catalog_and_demo(self):
        self.assertEqual(self.client.post("/trends/review", json={}).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/trends/review", json={}, headers={**HEADER, "origin": "https://elsewhere.example"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/trends/schema").json(), History.model_json_schema())
        vocabulary = self.client.get("/trends/catalog").json()
        for code in CAUSE_ORDER:
            self.assertIn(code, vocabulary["actions"])
            self.assertIn(code, catalog(True)["actions"])
        response = self.client.get("/trends/demo")
        self.assertEqual(len(response.json()["records"]), 720)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_review_excludes_events_but_links_to_exact_original_records(self):
        r = self.post("review", zone="HKT", profile="qradar")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["synthetic"])
        self.assertNotIn("EVENT-", r.text)
        self.assertNotIn("private-parser", r.text)
        self.assertNotIn("source-sensitive", r.text)
        rows = r.json()["evidence"]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(self.history["records"][row["index"]]["case"]["case_id"], row["case_id"])
        self.assertEqual(r.json()["rules"][0]["patterns"][0]["witnesses"], [row["index"] for row in rows])

    def test_import_validates_duplicate_keys_before_rendering_a_history(self):
        def upload(text):
            return self.client.post(
                "/trends/open",
                content=text.encode("utf8"),
                headers={**HEADER, "Content-Type": "application/json"},
            )

        self.assertEqual(upload(json.dumps(self.history)).json(), self.history)
        self.assertIn("Duplicate JSON key", upload('{"private":"SENSITIVE","private":2}').text)
        self.assertEqual(upload("broken input").status_code, 422)
        self.history["records"][0]["case"]["rows"] = "BAD-EVENT"
        # A CSV header with no rows supplies no evidence. Malformed JSON is a parser error.
        self.assertEqual(self.post("review").json()["evidence"][0]["outcome"], "unknown")
        self.history["records"][0]["case"]["rows"] = '[{"id":"BAD-EVENT"'
        r = upload(json.dumps(self.history))
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("BAD-EVENT", r.text)

    def test_duplicate_attestations_cannot_change_a_review_or_report(self):
        text = json.dumps({"history": self.history}).replace(
            '"alerts_complete": true', '"alerts_complete": false, "alerts_complete": true', 1
        )
        for endpoint in ("review", "report/html"):
            res = self.client.post(
                "/trends/" + endpoint,
                content=text.encode(),
                headers={**HEADER, "Content-Type": "application/json"},
            )
            self.assertEqual(res.status_code, 422)
            self.assertIn("Duplicate JSON key", res.text)
            self.assertNotIn("source-sensitive", res.text)

    def test_untrusted_content_is_absent_from_validation_errors(self):
        self.history["records"][0]["case"]["source"] = {"SENSITIVE": 0}
        for k in ("review", "report/html"):
            r = self.post(k)
            self.assertEqual(r.status_code, 422)
            self.assertNotIn("SENSITIVE", r.text)
            self.assertIn("Observation 1", r.text)
        self.history = local_history()
        self.history["records"][1]["SENSITIVE"] = True
        r = self.post("review")
        self.assertNotIn("SENSITIVE", r.text)
        self.assertIn("Observation 2", r.text)

    def test_rejects_malformed_month_zone_profile_masks_and_unsafe_field_coercion(self):
        for payload in (
            dict(month="2026-00"),
            dict(month="2026-13"),
            dict(month="2026-1"),
            dict(profile="qradar/extra"),
            dict(zone="unknown"),
            dict(profile="graylog"),
            dict(client_score=100),
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.post("review", **payload).status_code, 422)
        for opts in (dict(masked=False), dict(local_ai="yes"), dict(audience="technical", local_ai=True)):
            self.assertEqual(self.report(**opts).status_code, 422)
        self.assertEqual(self.post("report/html", zone="UTC", options={"zone": "HKT"}).status_code, 422)
        for patch_value in ({"alerts_complete": "true"}, {"expected": "undecided"}, {"rule": "  "}):
            h = deepcopy(self.history)
            h["records"][0].update(patch_value)
            self.assertEqual(self.post("review", history=h).status_code, 422)
        for policy in (
            {"min_samples": True},
            {"latency_seconds": -1},
            {"drop_points": 101},
            {"repeat_days": 1},
            {"health_floor": 0},
            {"drift_seconds": 86401},
            {"extra": 1},
        ):
            self.assertEqual(
                self.post("review", history={**self.history, "policy": policy}).status_code, 422
            )

    def test_monthly_audiences_and_links_are_masked_in_both_languages(self):
        for lang in ("zh-HK", "en"):
            for mode in ("full", "executive", "technical"):
                with self.subTest(language=lang, mode=mode):
                    r = self.report(lang, mode, zone="HKT")
                    self.assertEqual(r.status_code, 200)
                    self.assertIn(f"2026-11-{lang}-{mode}-masked.html", r.headers["content-disposition"])
                    self.assertEqual(r.headers["X-Report-AI"], "off")
                    self.assertIn("2026-11 HKT", r.text)
                    self.assertIn("本機覆核" if lang == "zh-HK" else "Local review", r.text)
                    self.assertIn("default-src 'none'", r.text)
                    for text in [
                        "<script",
                        "LAB-",
                        "EVENT-",
                        "confidential",
                        "Private review",
                        "source-sensitive",
                        "private-parser",
                        "Synthetic identity feed",
                        "2026-11-02T",
                    ]:
                        self.assertNotIn(text, r.text)
                    doc = Anchors()
                    doc.feed(r.text)
                    expected = {"monthly", "work", "latency"}
                    if mode == "technical":
                        expected.remove("monthly")
                    if mode == "executive":
                        expected = {"monthly"}
                    self.assertEqual(doc.ids, expected)
                    self.assertEqual(
                        doc.links, ["#" + k for k in ("monthly", "work", "latency") if k in expected]
                    )

    def test_an_empty_month_has_no_invented_performance_or_discontinuous_curve(self):
        self.history["records"] = [self.history["records"][i] for i in (0, 2)]
        text = self.post("report/html", month="2026-12").text
        self.assertIn("No cases in this month", text)
        self.assertNotIn('stroke-width="3"', text)
        self.assertEqual(text.count("<circle "), 2)
        self.assertIn("No current cases", text)
        self.assertIn("<b>—</b>Detection health", text)

    def test_off_never_calls_ai_and_opt_in_sends_only_action_counts(self):
        with patch("app.local_answer", return_value="LATE\n") as model:
            before = self.post("review").json()
            self.report()
            model.assert_not_called()
            r = self.report("zh-HK", local_ai=True)
            self.assertEqual(r.headers["X-Report-AI"], "included")
            self.assertIn("本機 AI 選出的建議", r.text)
            self.assertIn(catalog(True)["actions"]["LATE"][1], r.text)
            prompt = model.call_args.args[0]
            self.assertEqual(json.loads(prompt[prompt.index("{") :]), before["actions"])
            for token in [
                "QRadar",
                "TRAINING",
                "LAB-",
                "EVENT-",
                "confidential",
                "Private review",
                "private-parser",
                "2026-11",
            ]:
                self.assertNotIn(token, prompt)
            self.assertEqual(before, self.post("review").json())
            model.assert_called_once()

    def test_invalid_choice_absent_model_and_no_tasks_keep_the_normal_report(self):
        normal = self.report().content
        with patch("app.local_answer", return_value="<script>FAKE</script>"):
            r = self.report(local_ai=True)
            self.assertEqual(r.headers["X-Report-AI"], "no-selection")
            self.assertEqual(r.content, normal)
        for status in (409, 502):
            with patch("app.local_answer", side_effect=HTTPException(status, "model text")):
                r = self.report(local_ai=True)
                self.assertEqual(r.headers["X-Report-AI"], "unavailable")
                self.assertEqual(r.content, normal)
        with patch("app.local_answer") as model:
            r = self.post("report/html", month="2025-01", options={"local_ai": True})
            self.assertEqual(r.headers["X-Report-AI"], "no-selection")
            model.assert_not_called()

    def test_pdf_failure_is_sanitized(self):
        with patch("app.pdf_report", side_effect=RuntimeError("internal path")):
            r = self.report(kind="pdf")
            self.assertEqual(r.status_code, 503)
            self.assertNotIn("internal path", r.text)

    def test_starter_and_monthly_examples_match_current_release(self):
        self.assertEqual(
            History.model_validate_json((SAMPLES / "starter.json").read_bytes()), starter_history()
        )
        self.history = self.client.get("/trends/demo").json()
        for lang in ("en", "zh-HK"):
            sample = SAMPLES / f"MissedSignal-v09-trends-{lang}.html"
            original = sample.read_text(encoding="utf8")
            self.assertEqual(original.count(" / v0.9.0</span>"), 3)
            expected = original.replace(" / v0.9.0</span>", f" / v{RELEASE}</span>")
            self.assertEqual(expected, self.report(lang, zone="HKT").text)


class Batch(TestCase):
    def run_cli(self, *params):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(list(map(str, params)))
        return status, out.getvalue(), err.getvalue()

    def test_summary_and_tier_exit_code_use_the_same_scoped_result(self):
        args = ("--history", SAMPLES / "starter.json", "--profile", "elastic", "--zone", "HKT")
        status, out, err = self.run_cli(*args, "--fail-on", "P1")
        self.assertEqual((status, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["priorities"]["P2"], 1)
        self.assertEqual(data["cases"], 5)
        self.assertEqual(self.run_cli(*args, "--fail-on", "P2")[0], 3)
        self.assertEqual(self.run_cli(*args, "--month", "2025-02", "--fail-on", "P1")[0], 3)

    def test_aggregate_export_drops_witnesses_and_does_not_overwrite(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "history.json"
            src.write_text(json.dumps(local_history()), encoding="utf8")
            out = Path(tmp) / "summary.json"
            args = ("--history", src, "--out", out)
            self.assertEqual(self.run_cli(*args)[0], 0)
            body = out.read_text(encoding="utf8")
            for key in (
                "Private review",
                "source-sensitive",
                "private-parser",
                "witnesses",
                "LAB-",
                "confidential",
                "case_id",
                "EVENT-",
            ):
                self.assertNotIn(key, body)
            self.assertEqual(json.loads(body)["priorities"]["P1"], 2)
            self.assertEqual(self.run_cli(*args)[0], 1)
            self.assertEqual(out.read_text(encoding="utf8"), body)
            src.write_text('{"private":"BAD","private":1}', encoding="utf8")
            status, _, err = self.run_cli("--history", src)
            self.assertEqual(status, 1)
            self.assertNotIn("BAD", err)
