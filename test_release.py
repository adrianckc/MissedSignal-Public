"""Release contracts for loopback deployment, evidence boundaries and the portable demo."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
import httpx
import yaml

from app import app
from assurance import PROFILES_ORDER
from corpus import CLOCKS
from doctor import HEADERS, main, online
from engine import RELEASE, analyze
from interview import interview_html
from portfolio import KIT, build, verify
from readiness import BRIEFS, ROOT, checks, is_pdf
from showcase import DELAYS, WINDOWS, demo_case, demo_html, exercise


class Readiness(TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_probes_are_independent_of_ai_and_pdf_renderer(self):
        with (
            patch.dict(os.environ, SOC_LOCAL_MODEL="never-contact-this"),
            patch("app.local_answer", side_effect=AssertionError("AI contacted")) as model,
            patch("app.pdf_report", side_effect=RuntimeError) as renderer,
        ):
            self.assertEqual(self.client.get("/health/live").json(), dict(status="live", release=RELEASE))
            reply = self.client.get("/health/ready")
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(
                reply.json(),
                dict(
                    status="ready",
                    release=RELEASE,
                    checks=dict(workspace=True, samples=True, replay=True, briefs=True),
                ),
            )
            self.assertEqual(reply.headers["Cache-Control"], "no-store")
            model.assert_not_called()
            renderer.assert_not_called()

    def test_unavailable_assets_return_503_without_leaking_paths(self):
        with TemporaryDirectory() as folder, patch("app.ROOT", Path(folder)):
            failed = self.client.get("/health/ready")
            self.assertEqual(failed.status_code, 503)
            self.assertEqual(
                failed.json()["checks"], dict(workspace=False, samples=False, replay=True, briefs=False)
            )
            self.assertNotIn(folder, failed.text)
            self.assertEqual(self.client.get("/health/live").status_code, 200)
            self.assertEqual(self.client.get("/briefs/en.pdf").status_code, 503)
        with patch("readiness.analyze", side_effect=ValueError("private evidence")):
            failed = self.client.get("/health/ready")
            self.assertEqual(failed.status_code, 503)
            self.assertFalse(failed.json()["checks"]["replay"])
            self.assertNotIn("private evidence", failed.text)

    def test_stale_ui_and_truncated_briefs(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "static").mkdir()
            for name in ("index.html", "app.css", "demo.css", "demo.js"):
                (root / "static" / name).write_bytes((ROOT / "static" / name).read_bytes())
            (root / "static/app.js").write_text("v0.9.0", encoding="utf8")
            for name in BRIEFS.values():
                (root / name).parent.mkdir(exist_ok=True, parents=True)
                (root / name).write_bytes(b"%PDF-1.4\ntruncated")
            self.assertFalse(checks(root)["workspace"])
            self.assertFalse(checks(root)["briefs"])

    def test_hosts_headers_and_length_guard(self):
        for route in ("/health/live", "/health/ready", "/demo", "/briefs/en.pdf"):
            self.assertEqual(self.client.get(route, headers={"host": "elsewhere.invalid"}).status_code, 400)
        for length in ("4000001", "9" * 5000, "-1", "x"):
            reply = self.client.post("/analyze", json={}, headers={**HEADERS, "Content-Length": length})
            self.assertEqual(reply.status_code, 413)
        for reply in (self.client.get("/demo"), self.client.post("/analyze", json={}), reply):
            self.assertEqual(reply.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(reply.headers["Referrer-Policy"], "no-referrer")
            self.assertIn("frame-ancestors 'none'", reply.headers["Content-Security-Policy"])
            self.assertEqual(reply.headers["Cache-Control"], "no-store")

    def test_running_service_exercises_all_profiles_without_a_model(self):
        with patch.dict(os.environ, SOC_LOCAL_MODEL=""), patch("app.local_answer") as model:
            result = online(self.client, require_ai_off=True)
            self.assertTrue(all(result.values()), result)
            self.assertEqual(
                {k for k in result if k.startswith("replay/")}, {"replay/" + p for p in PROFILES_ORDER}
            )
            self.assertTrue(result["html/en"] and result["html/zh-HK"])
            model.assert_not_called()

    def test_optional_pdf_is_checked_only_on_request(self):
        with patch("app.pdf_report", side_effect=RuntimeError()) as renderer:
            self.assertTrue(all(online(self.client).values()))
            renderer.assert_not_called()
            failures = {k for k, v in online(self.client, pdf=True).items() if not v}
            self.assertEqual(failures, {"pdf/en", "pdf/zh-HK"})

    def test_doctor_does_not_send_input_to_an_unrecognized_process(self):
        # A redirect, client error, or server error must all stop the doctor
        # before case data is sent. Runtime HTTPX does not follow redirects.
        for status in (302, 403, 503):
            with self.subTest(status=status):
                requests = []

                def respond(request):
                    requests.append(request)
                    return httpx.Response(status, headers={"location": "https://example.invalid/"})

                with httpx.Client(
                    base_url="http://127.0.0.1:8765", transport=httpx.MockTransport(respond)
                ) as client:
                    self.assertEqual(online(client, pdf=True), {"live": False})
                self.assertEqual([r.url.path for r in requests], ["/health/live"])

    def test_cli_nonzero_on_failure_and_bad_arguments(self):
        with redirect_stdout(StringIO()) as output, patch("doctor.checks", return_value={"replay": False}):
            self.assertEqual(main(["--json"]), 1)
            self.assertFalse(json.loads(output.getvalue())["ok"])
        for args in (["--port", "65536"], ["--port", "0"], ["--pdf"], ["--require-ai-off"]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as caught:
                main(args)
            self.assertEqual(caught.exception.code, 2)

    def test_model_unavailable_preserves_replay_and_reports(self):
        sample = demo_case("splunk")
        original = self.client.post("/analyze", json=sample, headers=HEADERS).json()
        with patch.dict(os.environ, SOC_LOCAL_MODEL="local-only", SOC_LOCAL_PORT="0"):
            self.assertEqual(self.client.post("/summary", json=sample, headers=HEADERS).status_code, 502)
            for lang in BRIEFS:
                response = self.client.post(
                    "/reports/html",
                    headers=HEADERS,
                    json=dict(case=sample, options=dict(local_ai=True, language=lang)),
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["X-Report-AI"], "unavailable")
                self.assertIn(f'lang="{lang}"', response.text)
            self.assertEqual(original, self.client.post("/analyze", json=sample, headers=HEADERS).json())


class InterviewKit(TestCase):
    def test_all_216_trials_have_expected_clock_boundaries(self):
        dataset = exercise()
        self.assertEqual(set(dataset["profiles"]), set(CLOCKS))
        self.assertEqual(len(dataset["profiles"]), 12)
        self.assertEqual(
            (dataset["event"], dataset["received"], dataset["visible"][121]), ("10:01", "10:03", "10:10:01")
        )
        for profile, item in dataset["profiles"].items():
            self.assertEqual(item["fields"], CLOCKS[profile])
            self.assertEqual(len(item["trials"]), 18)
            for m in WINDOWS:
                for delay in DELAYS:
                    with self.subTest(profile=profile, minutes=m, delay=delay):
                        trial = item["trials"][f"{m}/{delay}"]
                        second = (
                            "BELOW_THRESHOLD" if m == 5 else "MATCH" if delay <= 120 else "LATE_ARRIVAL"
                        )
                        third = "MATCH" if m == 20 else "BELOW_THRESHOLD"
                        outcomes = ["LATE_ARRIVAL", second, third]
                        self.assertEqual([r["result"] for r in trial["runs"]], outcomes)
                        self.assertEqual(trial["matches"], outcomes.count("MATCH"))
                        self.assertEqual(trial["repeat_event_hits"], int(m == 20 and delay <= 120))
                        self.assertEqual(trial["unique_events"], int("MATCH" in outcomes))

    def test_receipt_and_recorded_outcomes_are_immutable(self):
        for p in CLOCKS:
            for delay in (0, 120, 121, 300):
                r = analyze(demo_case(p, 20, delay))
                self.assertEqual(r["timeline"][0]["ingested"][11:19], "10:03:00")
                self.assertEqual([x["observed_alerts"] for x in r["runs"]], [0, 0, 0])
                self.assertEqual([x["observed_alerts"] for x in r["trial"]], [None, None, None])

    def test_demo_has_no_imports_from_investigations(self):
        with patch.dict(os.environ, SOC_LOCAL_MODEL="private-model"), patch("app.local_answer") as model:
            client = TestClient(app)
            page = client.get("/demo")
            self.assertEqual(page.text, demo_html())
            self.assertNotIn("private-model", page.text)
            self.assertNotIn("LAB-001", page.text)
            self.assertNotIn("/examples", page.text)
            self.assertIn("default-src 'none'", page.text)
            model.assert_not_called()
            for lang in BRIEFS:
                self.assertTrue(is_pdf(client.get(f"/briefs/{lang}.pdf").content))
            self.assertEqual(client.get("/briefs/other.pdf").status_code, 404)

    def test_archive_and_printable_guides_match_release(self):
        self.assertEqual(verify(), sha256(KIT.read_bytes()).hexdigest())
        with ZipFile(KIT) as archive:
            names = set(archive.namelist())
            self.assertEqual(
                names,
                {
                    "index.html",
                    "README.txt",
                    "NOTICES.txt",
                    "LICENSE",
                    "NOTICE",
                    "static/demo.js",
                    "static/demo.css",
                    "briefs/en.html",
                    "briefs/zh-HK.html",
                    "briefs/en.pdf",
                    "briefs/zh-HK.pdf",
                    "SHA256SUMS",
                },
            )
            for line in archive.read("SHA256SUMS").decode().splitlines():
                digest, name = line.split("  ")
                self.assertEqual(sha256(archive.read(name)).hexdigest(), digest)
            for lang in BRIEFS:
                html = interview_html(lang)
                self.assertNotIn("<script", html)
                self.assertEqual(html.count("<article>"), 3)
                self.assertIn("+121 s", html)
                self.assertEqual(archive.read("briefs/" + lang + ".html").decode(), html)
            self.assertEqual(archive.read("index.html").decode(), demo_html())

    def test_archive_rejects_extra_files_and_substitution(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "kit.zip"
            build(path)
            verify(path)
            with ZipFile(path, "a") as archive:
                archive.writestr("../unexpected.txt", "never extract")
            with self.assertRaises(ValueError):
                verify(path)
            with ZipFile(path, "w") as dest, ZipFile(KIT) as source:
                for info in source.infolist():
                    dest.writestr(info, b"x" if info.filename == "index.html" else source.read(info))
            with self.assertRaises(ValueError):
                verify(path)


class Deployment(TestCase):
    def test_container_default_and_model_overlay_are_separate(self):
        default = yaml.safe_load((ROOT / "compose.yaml").read_bytes())["services"]
        self.assertEqual(set(default), {"app"})
        app_spec = default["app"]
        self.assertTrue(app_spec["read_only"])
        self.assertEqual(app_spec["cap_drop"], ["ALL"])
        self.assertIn("no-new-privileges:true", app_spec["security_opt"])
        self.assertEqual(len(app_spec["ports"]), 1)
        self.assertTrue(app_spec["ports"][0].startswith("127.0.0.1:"))
        self.assertFalse(app_spec.get("volumes"))
        self.assertFalse(app_spec.get("environment"))
        overlay = yaml.safe_load((ROOT / "compose.ollama.yaml").read_bytes())["services"]
        self.assertNotIn("ports", overlay["ollama"])
        self.assertEqual(overlay["ollama"]["network_mode"], "service:app")
        self.assertEqual(overlay["ollama"]["environment"]["OLLAMA_NO_CLOUD"], "1")
        self.assertEqual(overlay["ollama"]["environment"]["OLLAMA_HOST"], "127.0.0.1:11434")
        self.assertIn(":?", overlay["app"]["environment"]["SOC_LOCAL_MODEL"])

    def test_docker_context_is_a_closed_allowlist(self):
        rules = [
            line
            for line in (ROOT / ".dockerignore").read_text().splitlines()
            if line and not line.startswith("#")
        ]
        self.assertEqual(rules.pop(0), "**")
        for line in rules:
            self.assertTrue(line.startswith("!"))
            self.assertFalse(set("*?[]") & set(line))
            path = Path(line[1:])
            self.assertFalse(path.is_absolute() or ".." in path.parts)
            self.assertTrue((ROOT / path).is_file())
            self.assertNotIn(path.parts[0], {"output", "private", "tmp", ".git", ".env", "node_modules"})
        self.assertIn("!static/demo.js", rules)
        for name in BRIEFS.values():
            self.assertIn("!" + name, rules)
