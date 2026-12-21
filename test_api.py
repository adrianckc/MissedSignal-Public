import json
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import app, examples, NAME

HEAD = {"X-Local-Review": "1"}


class LocalApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.case = next(iter(examples()["cases"].values()))

    def test_origin_and_host(self):
        self.assertEqual(self.client.post("/analyze", json={}).status_code, 403)
        self.assertEqual(self.client.post("/analyze", json=self.case, headers={
            **HEAD, "origin":"https://example.com"}).status_code, 403)
        self.assertEqual(self.client.get("/", headers={"host":"example.com"}).status_code, 400)

    def test_schema(self):
        self.assertIn("case_id", self.client.get("/schema").json()["properties"])
        self.assertEqual(self.client.post("/analyze", headers=HEAD, json={}).status_code, 422)

    def test_stable_digest(self):
        def digest(payload):
            return self.client.post("/analyze", headers=HEAD, json=payload).json()["input_sha256"]
        original = digest(self.case)
        self.assertEqual(original, digest(dict(reversed(list(self.case.items())))))
        self.case["case_id"] = "different"
        self.assertNotEqual(original, digest(self.case))

    @patch.dict(os.environ, {"SOC_LOCAL_MODEL":""})
    @patch("app.httpx.Client")
    def test_disabled(self, model):
        self.assertEqual(self.client.post("/explain", headers=HEAD, json=self.case).status_code, 409)
        model.assert_not_called()

    @patch.dict(os.environ, {"SOC_LOCAL_MODEL":"test", "SOC_LOCAL_PORT":"1234"})
    @patch("app.httpx.Client")
    def test_local_ai_boundary(self, model):
        self.case["case_id"] = "PRIVATE-CASE"
        self.case["source" if NAME == "MissedSignal" else "subject"] = "PRIVATE-SOURCE"
        post = model.return_value.__enter__.return_value.post
        post.return_value.raise_for_status.return_value.json.return_value = {
            "choices":[{"message":{"content":"test note"}}]}
        out = self.client.post("/explain", headers=HEAD, json=self.case)
        self.assertEqual(out.json(), {"note":"test note"})
        self.assertEqual(post.call_args.args[0], "http://127.0.0.1:1234/v1/chat/completions")
        prompt = json.dumps(post.call_args.kwargs)
        for marker in ("PRIVATE", "EV-01", "example.invalid", "2026-12-01"):
            self.assertNotIn(marker, prompt)
        self.assertFalse(model.call_args.kwargs["trust_env"])
        self.assertFalse(model.call_args.kwargs["follow_redirects"])
