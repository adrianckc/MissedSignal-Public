"""Exercise the review state machine, CI policy and the independent role of evidence."""

from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from corpus import encode
from engine import analyze
from lifecycle import Draft, Move, Selection, Suite, draft, transition, evaluate, replay
from rulebook import DEMO, load_package, main, verify_history, unpack

ORIGIN = datetime(2026, 12, 10, 4, tzinfo=timezone.utc)


def propose(suite, source, lookback=10, threshold=3):
    return draft(
        Draft(
            suite=suite,
            settings=dict(source=source, lookback=lookback, threshold=threshold),
            actor="Engineer",
            note="Check change",
        ),
        at=ORIGIN,
    )


def move(pack, action, actor="Reviewer", at=None):
    return transition(
        Move(package=pack, action=action, actor=actor, note="Review check"),
        at=at or ORIGIN + timedelta(hours=1),
    )


class Lifecycle(TestCase):
    def setUp(self):
        self.pack = load_package(DEMO)
        self.suite = self.pack.suite.model_copy(deep=True)
        self.suite.profiles = ["sentinel"]
        self.source = self.pack.revisions[2].source

    def test_demo_catches_then_prevents_false_positives(self):
        r = evaluate(Selection(package=self.pack))
        self.assertEqual([x["state"] for x in r["history"]], ["superseded", "rejected", "approved"])
        self.assertEqual([x["points"] for x in r["history"]], [100, 80, 100])
        self.assertEqual(
            (r["active"], r["baseline"], r["candidate"], r["quality"]["against"]), (3, 2, 3, 1)
        )
        self.assertEqual(len(r["profiles"]), 12)
        self.assertEqual(r["summary"]["total"], 84)
        self.assertEqual(r["summary"]["improved"], 24)
        self.assertEqual(
            {tuple(c["path"]) for c in r["changes"]},
            {
                ("sigma", "detection", "approved"),
                ("sigma", "detection", "condition"),
                ("sigma", "modified"),
            },
        )
        for item in r["profiles"].values():
            self.assertEqual(item["before"]["FP"], 2)
            self.assertEqual(item["after"]["FP"], 0)
            self.assertEqual(item["after"]["TP"], 3)
            self.assertEqual(item["after"]["TN"], 4)
        prior = evaluate(Selection(package=self.pack, candidate=2))
        self.assertEqual(prior["summary"]["regressed"], 24)
        self.assertEqual(prior["quality"]["failures"], ["negative", "regression", "score"])
        self.assertEqual(
            [c for c in prior["changes"] if c["path"] == ["lookback"]],
            [dict(path=["lookback"], before=5, after=10)],
        )
        first = evaluate(Selection(package=self.pack, candidate=1))
        self.assertIsNone(first["baseline"])
        self.assertIsNone(first["summary"]["before"])
        self.assertEqual(first["changes"], [])
        with self.assertRaises(ValueError):
            evaluate(Selection(package=self.pack, candidate=2, baseline=2))

    def test_approval_does_not_depend_on_comparison_view(self):
        rev = evaluate(Selection(package=self.pack, baseline=1))
        self.assertEqual(rev["summary"]["improved"], 0)
        self.assertTrue(rev["quality"]["passed"])
        self.assertEqual(rev["quality"]["against"], 1)
        index = next(
            row["index"]
            for row in rev["rows"]
            if row["profile"] == "qradar" and row["case_id"] == "S7-3-300"
        )
        raw = replay(Selection(package=self.pack), index)
        self.assertEqual(raw["profile"], "qradar")
        self.assertEqual(raw["case_id"], "S7-3-300")
        investigation = analyze(raw)
        self.assertEqual(investigation["runs"][0]["prediction"], "MATCH")
        self.assertEqual(investigation["related_replays"][0]["runs"][0]["prediction"], "BELOW_THRESHOLD")
        with self.assertRaises(ValueError):
            replay(Selection(package=self.pack), -1)

    def test_reject_threshold_failure_even_with_ninety_points(self):
        pack, r = propose(self.suite, self.source, threshold=10)
        self.assertEqual(r["quality"]["points"], 90)
        self.assertEqual(r["quality"]["failures"], ["positive"])
        submitted, _ = move(pack, "submit", "Engineer")
        with self.assertRaisesRegex(ValueError, "blocked"):
            move(submitted, "approve")
        rejected, r = move(submitted, "reject")
        self.assertEqual(r["quality"]["state"], "rejected")
        self.assertEqual(len(pack.revisions[-1].steps), 1)
        self.assertEqual(len(rejected.revisions[-1].steps), 3)
        self.assertIsNone(r["active"])

    def test_approval_requires_independent_label_and_chronology(self):
        pack, _ = propose(self.suite, self.source)
        with self.assertRaisesRegex(ValueError, "transition"):
            move(pack, "approve")
        with self.assertRaisesRegex(ValueError, "chronological"):
            move(pack, "submit", at=ORIGIN - timedelta(minutes=1))
        submitted, _ = move(pack, "submit", "Change desk")
        for actor in ("eNGINEER", "change desk"):
            with self.assertRaisesRegex(ValueError, "distinct"):
                move(submitted, "approve", actor)
        approved, r = move(submitted, "approve")
        self.assertEqual(r["active"], 1)
        closed, r = move(approved, "retire")
        self.assertEqual(r["quality"]["state"], "retired")
        self.assertIsNone(r["active"])
        with self.assertRaisesRegex(ValueError, "closed"):
            draft(Draft(package=closed, restore=1, actor="A", note="Restore"))

    def test_restore_appends_and_reopens_review(self):
        new, r = draft(Draft(package=self.pack, restore=1, actor="A", note="Restore R1"), at=ORIGIN)
        self.assertEqual(new.revisions[:3], self.pack.revisions)
        self.assertEqual(new.revisions[-1].sha256, self.pack.revisions[0].sha256)
        self.assertEqual(new.revisions[-1].restored_from, 1)
        self.assertEqual(r["quality"]["state"], "draft")
        self.assertEqual(r["active"], 3)
        with self.assertRaisesRegex(ValueError, "approved"):
            draft(Draft(package=self.pack, restore=2, actor="A", note="Restore"))
        with self.assertRaisesRegex(ValueError, "Resolve"):
            draft(Draft(package=new, restore=1, actor="A", note="Restore"))
        submitted, _ = move(new, "submit", "A")
        approved, r = move(submitted, "approve", "B")
        self.assertEqual(r["active"], 4)
        self.assertEqual(r["history"][2]["state"], "superseded")
        verify_history(self.pack, approved)

    def test_changed_inputs_and_forged_states_rejected(self):
        for prop in ("source", "suite", "number", "step"):
            p = self.pack.model_copy(deep=True)
            if prop == "source":
                p.revisions[0].source += "\n"
            elif prop == "suite":
                p.suite.tests[0].label = "benign"
            elif prop == "number":
                p.revisions[0].threshold = 1
            else:
                p.revisions[1].steps[-1].action = "approve"
            with self.subTest(prop=prop), self.assertRaises(ValueError):
                evaluate(Selection(package=p))
        for source in (
            self.source.replace("b5e9508e", "55e9508e"),
            self.source.replace("authentication", "file_event"),
        ):
            with self.assertRaises(ValueError):
                draft(
                    Draft(
                        package=self.pack,
                        actor="A",
                        note="Propose",
                        settings=dict(source=source, lookback=10, threshold=3),
                    )
                )

    def test_evidence_and_repeat_hit_gates(self):
        for mutate in ("status", "complete", "available", "estimate", "empty"):
            tests = self.suite.model_copy(deep=True)
            c = tests.tests[0].case
            if mutate == "status":
                c["runs"][0]["status"] = "failed"
            elif mutate == "complete":
                c["complete"] = False
            elif mutate == "available":
                c["rows"][0].pop("available")
                tests.mode = "exports"
                tests.profiles = ["generic"]
            elif mutate == "estimate":
                c["estimate"] = True
            else:
                tests.tests = tests.tests[3:]
            _, r = propose(tests, self.source)
            self.assertFalse(r["quality"]["passed"])
            self.assertIn("controls" if mutate == "empty" else "evidence", r["quality"]["failures"])
        tests = self.suite.model_copy(deep=True)
        tests.tests[0].case["runs"].append(
            dict(at="2026-12-01T10:20:00Z", end="2026-12-01T10:20:00Z", status="ok")
        )
        pack, _ = propose(tests, self.source, lookback=5)
        pack, _ = move(pack, "submit", "Engineer")
        pack, _ = move(pack, "approve")
        _, r = draft(
            Draft(
                package=pack,
                actor="A",
                note="Expand",
                settings=dict(source=self.source, threshold=3, lookback=10),
            ),
            at=ORIGIN + timedelta(hours=2),
        )
        self.assertEqual(r["summary"]["after"]["TP"], 3)
        self.assertEqual(r["quality"]["failures"], ["regression"])
        self.assertEqual(r["summary"]["regressed"], 1)

    def test_quality_metadata_and_status(self):
        for source, key in [
            (self.source.replace("status: test", "status: deprecated"), "status"),
            (self.source.replace("attack.t1110.001", "attack.t9999"), "technique"),
            (self.source.replace("level: medium", ""), "severity"),
            (
                self.source.replace("Password changes and scheduled client retries", "Unknown"),
                "falsepositives",
            ),
        ]:
            _, r = propose(self.suite, source)
            self.assertFalse(r["quality"]["checks"][key])
            self.assertEqual(r["quality"]["passed"], key != "status")
        _, r = propose(
            self.suite, self.source.replace("level: medium", "").replace("attack.t1110.001", "attack.t9999")
        )
        self.assertEqual(r["quality"]["failures"], ["score"])

    def test_exports_use_existing_profile_envelopes_and_mappings(self):
        targets = ["qradar", "sentinel", "splunk", "custom"]
        suite = Suite(
            mode="exports",
            profiles=targets,
            logsource=self.suite.logsource,
            tests=[dict(label=t.label, case=encode(t.case, p)) for p in targets for t in self.suite.tests],
        )
        _, r = propose(suite, self.source)
        self.assertEqual(r["summary"]["total"], 28)
        self.assertTrue(r["quality"]["passed"])
        suite.profiles.append("elastic")
        _, r = propose(suite, self.source)
        self.assertIn("controls", r["quality"]["failures"])
        self.assertEqual(r["profiles"]["elastic"]["total"], 0)
        suite.tests[-1].case["mapping"]["outcome"] = "other"
        with self.assertRaisesRegex(ValueError, "mapping"):
            propose(suite, self.source)

    def test_export_kit_cross_vendor_mappings(self):
        path = DEMO.parents[1] / "samples" / "rules" / "export-suite.json"
        suite = Suite.model_validate(json.loads(path.read_text(encoding="utf8")))
        _, result = propose(suite, self.source)
        self.assertTrue(result["quality"]["passed"])
        self.assertEqual(result["summary"]["total"], 8)
        self.assertEqual(result["summary"]["after"]["TP"], 4)
        self.assertEqual(result["summary"]["after"]["TN"], 4)
        for test in suite.tests:
            if test.case["profile"] == "sentinel":
                test.case["mapping"]["authorized_test"] = "UnexpectedColumn"
        _, result = propose(suite, self.source)
        self.assertEqual(result["profiles"]["sentinel"]["after"]["UNKNOWN"], 2)
        self.assertEqual(result["summary"]["after"]["UNKNOWN"], 2)
        self.assertIn("evidence", result["quality"]["failures"])

    def test_portable_budget_precedes_encoding(self):
        self.suite.profiles = self.pack.suite.profiles
        self.suite.tests[0].case["rows"] *= 8000
        with patch("rule_checks.encode") as encode_rows:
            with self.assertRaisesRegex(ValueError, "250,000"):
                propose(self.suite, self.source)
            encode_rows.assert_not_called()

    def test_portable_rows_reordered_and_duplicate_controls(self):
        c = self.suite.tests[0].case
        c["rows"][1] = dict(reversed(list(c["rows"][1].items())))
        _, r = propose(self.suite, self.source)
        self.assertTrue(r["quality"]["passed"])
        c["runs"][0]["alerts"] = 1
        with self.assertRaisesRegex(ValueError, "alerts"):
            propose(self.suite, self.source)
        c["runs"][0].pop("alerts")
        self.suite.tests[1].case["rows"] = deepcopy(c["rows"])
        with self.assertRaisesRegex(ValueError, "distinct case"):
            propose(self.suite, self.source)


class CommandTests(TestCase):
    def run_cli(self, args, code=0):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            result = main([str(a) for a in args])
        self.assertEqual(result, code, out.getvalue())
        return out.getvalue()

    def test_lint_support_is_distinct_from_an_approval(self):
        self.assertIn("No controls replayed", self.run_cli(["lint", DEMO / "r003.yml"]))
        with TemporaryDirectory() as temp:
            path = Path(temp) / "rule.yml"
            text = (DEMO / "r003.yml").read_text(encoding="utf8")
            path.write_text(text.replace("outcome: failure", "outcome|regex: failure"), encoding="utf8")
            self.assertIn("modifier", self.run_cli(["lint", path], 2))

    def test_round_trip_and_no_overwrite(self):
        with TemporaryDirectory() as temp:
            bundle, folder = Path(temp) / "pack.json", Path(temp) / "rule"
            self.run_cli(["pack", DEMO, "--out", bundle])
            original = bundle.read_bytes()
            self.run_cli(["pack", DEMO, "--out", bundle], 2)
            self.assertEqual(bundle.read_bytes(), original)
            self.run_cli(["unpack", bundle, "--out", folder])
            self.assertEqual(load_package(folder), load_package(DEMO))
            self.assertIn("252 | PASS", self.run_cli(["check", folder, "--require-approved"]))
            path = folder / "r002.yml"
            path.write_text(path.read_text().replace("medium", "low"), encoding="utf8")
            self.assertIn("fingerprint", self.run_cli(["check", folder], 2))

    def test_ci_uses_git_base_and_refuses_rewrites_or_deletions(self):
        package = load_package(DEMO)
        for key in ("revision", "step", "controls", "missing"):
            before = package.model_copy(deep=True)
            if key == "step":
                before.revisions[0].steps[-1].note = "First review"
            elif key == "controls":
                before.suite.tests[0].label = "benign"
            elif key == "revision":
                before.revisions.append(before.revisions[0])
            with patch(
                "rulebook.previous_packages",
                return_value={"gone" if key == "missing" else "authentication": before},
            ):
                self.run_cli(["check", "--base", "a" * 40], 2)
        self.assertIn("SHA", self.run_cli(["check", "--base", "HEAD"], 2))

    def test_cli_source_to_review_and_blocked_change(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            args = [
                "draft",
                "--suite",
                DEMO / "suite.json",
                "--source",
                DEMO / "r003.yml",
                "--lookback",
                "10",
                "--actor",
                "Engineer",
                "--note",
                "Evaluate",
            ]
            draft_file, pending, accepted = [root / name for name in ("a.json", "b.json", "c.json")]
            self.run_cli([*args, "--threshold", "3", "--out", draft_file])
            self.run_cli(["check", draft_file, "--require-approved"], 1)
            self.run_cli(
                ["move", draft_file, "submit", "--actor", "A", "--note", "Review", "--out", pending]
            )
            self.run_cli(
                ["move", pending, "approve", "--actor", "B", "--note", "Checked", "--out", accepted]
            )
            self.run_cli(["check", accepted, "--require-approved"])
            bad = root / "bad.json"
            self.run_cli([*args, "--threshold", "12", "--out", bad])
            self.assertIn("positive", self.run_cli(["check", bad], 1))

    def test_repository_requires_unique_ids_and_all_revision_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            pack = load_package(DEMO)
            unpack(pack, root / "first")
            unpack(pack, root / "second")
            with patch("rulebook.RULES", root):
                self.assertIn("Duplicate", self.run_cli(["check"], 2))
            (root / "first" / "r999.yml").write_text("not referenced", encoding="utf8")
            self.run_cli(["check", root / "first"], 2)
            bundle = root / "bad.json"
            bundle.write_text('{"version":1,"version":1}', encoding="utf8")
            self.assertIn("Duplicate", self.run_cli(["check", bundle], 2))
