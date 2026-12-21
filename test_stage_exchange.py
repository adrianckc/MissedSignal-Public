"""Stage files keep input precision and scope across the eight local tools."""

from copy import deepcopy
import json
from unittest import TestCase

from fastapi.testclient import TestClient
from app import app, NAME, examples
from stage_exchange import read_stage, checksum, STUDIES, check_study


class Exchange(TestCase):
    def setUp(self):
        self.case = deepcopy(next(iter(examples()["cases"].values())))
        self.data = dict(
            document=json.dumps(self.case),
            tenant=self.case.get("tenant", "blue-lab"),
            subject=self.case.get(
                "mailbox", self.case.get("subject", "demo@example.invalid")
            ),
            confirmed=True,
        )
        if NAME in STUDIES:
            self.data["investigation_id"] = "LAB-008"
        self.c = TestClient(app)
        self.addCleanup(self.c.close)

    def post(self, **kw):
        return self.c.post(
            "/workflow/stage", headers={"X-Local-Review": "1"}, json={**self.data, **kw}
        )

    def test_case_round_trip_and_raw_fallback(self):
        r = self.post().raise_for_status()
        self.assertIn(NAME + "-stage.json", r.headers["content-disposition"])
        self.assertEqual(r.headers["cache-control"], "no-store")
        if NAME in STUDIES:
            data = r.json()
            self.assertEqual(
                check_study(data, self.data["tenant"], self.data["subject"], "LAB-008"),
                NAME,
            )
            self.assertEqual(data["case"], self.case)
            self.assertEqual(data["case_id"], self.case["case_id"])
            self.assertNotIn("findings", data)
            return
        for src in (r.text, self.data["document"]):
            self.assertEqual(
                read_stage(src, NAME, self.data["tenant"], self.data["subject"]),
                self.case,
            )
        self.assertNotIn("findings", r.json())

    def test_manual_scope_and_input_required(self):
        for bad in (
            {"confirmed": False},
            {"confirmed": "yes"},
            {"tenant": " "},
            {"subject": " a"},
            {"document": "{"},
            {"document": "{}"},
            {"document": '{"id":1,"id":2}'},
        ):
            self.assertEqual(self.post(**bad).status_code, 422)
        if "tenant" in self.case:
            self.assertEqual(self.post(tenant="wrong").status_code, 422)
        if "subject" in self.case:
            self.assertEqual(self.post(subject="wrong").status_code, 422)
        if "mailbox" in self.case:
            self.assertEqual(self.post(subject="wrong").status_code, 422)
        if NAME in STUDIES:
            for key in (None, "", " PAD", "\n"):
                self.assertEqual(self.post(investigation_id=key).status_code, 422)
        else:
            self.assertEqual(self.post(investigation_id="another").status_code, 422)
        self.assertEqual(
            self.c.post("/workflow/stage", json=self.data).status_code, 403
        )

    def test_cross_scope_swap_and_edited_packet_rejected(self):
        r = self.post().raise_for_status()
        tenant, subject = self.data["tenant"], self.data["subject"]
        if NAME in STUDIES:
            data = r.json()
            for inputs in (
                ("wrong", subject, "LAB-008"),
                (tenant, "wrong", "LAB-008"),
                (tenant, subject, "other"),
            ):
                with self.assertRaises(ValueError):
                    check_study(data, *inputs)
            for kw in (
                {"format": "soc-stage/v1"},
                {"sha256": "0" * 64},
                {"case_id": "other"},
                {"extra": 1},
            ):
                with self.assertRaises(ValueError):
                    check_study({**data, **kw}, tenant, subject, "LAB-008")
            with self.assertRaises(ValueError):
                read_stage(r.text, NAME, tenant, subject)
            return
        for target in (
            ("other", tenant, subject),
            (NAME, "wrong", subject),
            (NAME, tenant, "wrong"),
        ):
            with self.assertRaises(ValueError):
                read_stage(r.text, *target)
        packet = r.json()
        packet["case"]["case_id"] = "OTHER"
        with self.assertRaises(ValueError):
            read_stage(json.dumps(packet), NAME, tenant, subject)
        packet.pop("sha256")
        with self.assertRaises(ValueError):
            read_stage(
                json.dumps(dict(packet, sha256=checksum(packet))), NAME, tenant, subject
            )

    def test_duplicate_and_non_finite_fields_rejected_before_export(self):
        for field in (
            '"case_id":"shadow"',
            '"count":1e999',
            '"count":NaN',
            '"count":"\ud800"',
        ):
            doc = self.data["document"][:-1] + "," + field + "}"
            if field.endswith('"\ud800"'):
                doc = doc.replace("\ud800", r"\ud800")
            self.assertEqual(self.post(document=doc).status_code, 422)
