"""Frozen full-report parity from the public v1.0.0 engine, and direct window oracle."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
import subprocess
import sys
import unittest

from fastapi.testclient import TestClient

from app import app
import benchmark
import corpus
import engine

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT / "benchmarks" / "indexed-replay-v100-sha256.json"
BASE = "66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80"
HEAD = {"X-Local-Review": "1"}


def generated(n, q, minutes, step=60, seed=0):
    """Only deterministic fictional event IDs and clocks. No actual exports."""
    rng = random.Random(seed)
    start = datetime(1969, 12, 31, 23, 57, 45, tzinfo=timezone.utc)
    rows = []
    for i in range(n):
        t = start + timedelta(seconds=step * (i // 2), microseconds=(i % 3))
        row = {"id": f"ev-{i}", "time": t.astimezone(timezone(timedelta(hours=8))).isoformat()}
        if i % 19:
            row["outcome"] = "success" if i % 13 else "failure"
        if i % 7:
            row["available"] = (t + timedelta(seconds=(i % 37)-2)).isoformat()
        if i % 11:
            row["ingested"] = (t + timedelta(seconds=5)).isoformat()
        rows.append(row)
    rng.shuffle(rows)
    # Execution times increase; evidence window ends need not be monotone.
    runs = []
    for i in range(q):
        at = start + timedelta(seconds=step * (i + 2) + 7)
        end = at - timedelta(seconds=step * (2 if i % 5 == 4 else 0) + 7)
        runs.append({"at": at.isoformat(), "end": end.astimezone(timezone(timedelta(hours=-5))).isoformat(),
                     "status": ["ok", "failed", "suppressed", "unknown"][i % 11 % 4],
                     "alerts": [None, 0, 1][i % 3]})
    return dict(case_id=f"synthetic-{seed}", source="Synthetic only", profile="generic", rows=rows,
                match={"outcome": "success"}, runs=runs, lookback=minutes,
                complete=bool(seed % 2), estimate=bool(seed % 3), threshold=2)


def cases():
    for path in sorted((ROOT / "examples").glob("*.json")):
        yield "example/" + path.name, json.loads(path.read_text(encoding="utf8"))
    rules = benchmark.versions(corpus.load("rules.json"))
    for profile in corpus.CLOCKS:
        for sample in corpus.scenarios():
            for key, rule in rules.items():
                yield f"{profile}/{sample['id']}/{key}", benchmark.apply_version(
                    corpus.encode(sample["case"], profile), rule)
    # Force the large-input indexing path with mixed clocks, missing fields,
    # duplicate timestamps, shuffled input, non-monotone window ends and trials.
    for seed in range(40):
        payload = generated(120, 12, [1, 5, 60, 10080][seed % 4], seed=seed)
        payload["trial"] = 10
        yield f"generated/{seed}", payload
    for label, step, minutes in [("sparse", 60, 1), ("dense", 1, 10080)]:
        yield f"pair-cap/{label}", generated(1000, 250, minutes, step, seed=41)


def digest(report):
    # Exclude only the release label in each report, including the related reports.
    stable = dict(report)
    stable.pop("release")
    if "related_replays" in stable:
        stable["related_replays"] = [dict((k, v) for k, v in sub.items() if k != "release")
                                      for sub in stable["related_replays"]]
    return hashlib.sha256(json.dumps(stable, ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class IndexedReplay(unittest.TestCase):
    def test_frozen_report_parity(self):
        frozen = json.loads(REFERENCE.read_text(encoding="utf8"))
        self.assertEqual(frozen["baseline_commit"], BASE)
        seen = set()
        for label, payload in cases():
            with self.subTest(case=label):
                self.assertNotIn(label, seen)
                seen.add(label)
                self.assertEqual(digest(engine.analyze(payload)), frozen["reports"][label])
        self.assertEqual(seen, set(frozen["reports"]))
        self.assertEqual(len(seen), 3131)

    def test_direct_selector_oracle(self):
        # Independent linear membership oracle: arbitrary event order,
        # non-monotone and overlapping windows, pre-epoch and microsecond ties.
        rng = random.Random(739)
        base = datetime(1970, 1, 1, tzinfo=timezone.utc)
        def at(us):
            return base + timedelta(microseconds=us)
        fixed = [
            ([8, 2, 5, 5, 9, -2], [(2, 8), (-3, 5)]),
            ([], [(0, 1)]),
            ([0, 1, 2], [(0, 1), (1, 2)]),
            ([-1, 0, 1], [(-2, -1), (-1, 0)]),
        ]
        for _ in range(250):
            times = [rng.randint(-100, 100) for _ in range(rng.randrange(0, 300))]
            windows = [(a := rng.randint(-120, 120), a + rng.randint(1, 100))
                       for _ in range(rng.randrange(1, 50))]
            fixed.append((times, windows))
        for times, windows in fixed:
            events = {f"id-{i}": (at(t), None, None, [], False) for i, t in enumerate(times)}
            index = engine._WindowIndex(events)
            for start, end in windows:
                expected = [(ref, event) for ref, event in events.items()
                            if at(start) < event[0] <= at(end)]
                # Same instant represented in an offset timezone.
                left = at(start).astimezone(timezone(timedelta(hours=8)))
                right = at(end).astimezone(timezone(timedelta(hours=-5)))
                self.assertEqual(list(index.between(left, right)), expected)

    def test_budget_guards(self):
        over = generated(1001, 250, 1)
        with self.assertRaisesRegex(ValueError, "250,000 event/run pairs"):
            engine.analyze(over)
        runs_over = generated(1, 501, 1)
        with self.assertRaises(ValueError):
            engine.analyze(runs_over)
        primary = generated(500, 250, 1)
        primary.update(rule_id="primary", scope="synthetic")
        related = generated(501, 250, 1)
        related.update(case_id=primary["case_id"], rule_id="related", scope="synthetic")
        primary["related_rules"] = [related]
        with self.assertRaisesRegex(ValueError, "all rules together to 250,000"):
            engine.analyze(primary)

    def test_api_cli_full_report(self):
        # Existing public sample and larger indexed path through actual API/CLI.
        payload = generated(300, 15, 5, seed=41)
        payload["trial"] = 10
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.json"
            path.write_text(json.dumps(payload), encoding="utf8")
            result = subprocess.run([sys.executable, str(ROOT / "app.py"), str(path)],
                                    cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf8")
            cli = json.loads(result.stdout)
        api = TestClient(app).post("/analyze", headers=HEAD, json=payload)
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.json(), cli)
        expected = json.loads(json.dumps(engine.analyze(payload)))
        self.assertEqual({k: cli[k] for k in expected}, expected)
