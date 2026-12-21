"""Behavioral checks for evidence, time boundaries and preventive thresholds."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from unittest import TestCase

from assurance import PROFILES_ORDER
from corpus import encode
from engine import Case, normalize, replay
from trend_demo import demo_history, training_case, starter_history
from trend_evidence import History, Review, observations
from trends import calendar, distribution, evaluate

ROOT = Path(__file__).resolve().parent


def case(i=0, month=11, profile="generic", *, alerts=0, status="ok", expected="alert", delay=20, day=None):
    when = datetime(2026, month, day or i + 1, 9, i, tzinfo=timezone.utc)
    stamp = when - timedelta(minutes=2)
    row = {
        "time": stamp.isoformat(),
        "available": (stamp + timedelta(seconds=delay)).isoformat(),
        "ingested": (stamp + timedelta(seconds=4)).isoformat(),
        "x": "control" if expected == "quiet" else "wanted",
    }
    run = dict(at=when.isoformat(), end=when.isoformat(), alerts=alerts, status=status)
    data = dict(
        case_id=f"case-{month}-{i}",
        source="Private raw label",
        rows=[row],
        runs=[run],
        complete=True,
        match={"x": "wanted"},
        rule_id="ID",
    )
    return dict(rule="ID", expected=expected, alerts_complete=True, case=encode(data, profile))


def review(*records, policy=None, scope="test", **kwargs):
    return Review(
        history=History(version=1, scope=scope, records=list(records), policy=policy or {}), **kwargs
    )


def result(*records, **kwargs):
    return evaluate(review(*records, **kwargs))


def first(*records, **kwargs):
    return result(*records, **kwargs)["rules"][0]


class EvidenceTests(TestCase):
    def test_all_profiles_get_the_same_verdict_and_clocks_for_equivalent_events(self):
        for p in PROFILES_ORDER:
            with self.subTest(p):
                r = first(case(profile=p, delay=150))
                self.assertEqual(r["profile"], p)
                self.assertEqual(r["signals"], ["LATE"])
                self.assertEqual(r["current"]["miss_rate"], 100)
                self.assertEqual(r["current"]["search"], {"n": 1, "p50": 150, "p95": 150})
                self.assertEqual(r["current"]["ingest"]["p95"], 4)

    def test_recorded_alert_wins_over_late_replay_and_over_missing_export_attestation(self):
        record = case(alerts=2, delay=240)
        record["case"]["complete"] = False
        record["alerts_complete"] = False
        row = observations(review(record))[0]
        self.assertEqual(row["outcome"], "detected")
        self.assertNotIn("LATE", row["signals"])
        self.assertIn("COVERAGE", row["signals"])
        record["expected"] = "quiet"
        self.assertEqual(first(record)["action"], "NOISE")
        record["expected"] = "unlabeled"
        self.assertEqual(observations(review(record))[0]["outcome"], "unlabeled")

    def test_zero_guardrails_do_not_promote_unknowns_to_misses_or_verified_passes(self):
        for expected in ("alert", "quiet"):
            for change in (
                "unattested",
                "partial",
                "estimated",
                "unknown",
                "no-count",
                "suppressed",
                "no-search-clock",
                "no-events",
                "missing-field",
                "out-of-window",
            ):
                with self.subTest(expected=expected, change=change):
                    record = case(expected=expected)
                    c = record["case"]
                    if change == "unattested":
                        record["alerts_complete"] = False
                    elif change == "partial":
                        c["complete"] = False
                    elif change == "estimated":
                        c["estimate"] = True
                    elif change == "no-count":
                        c["runs"][0]["alerts"] = None
                    elif change == "no-search-clock":
                        c["rows"][0].pop("available")
                    elif change == "no-events":
                        c["rows"] = []
                    elif change == "missing-field":
                        c["rows"][0].pop("x")
                    elif change == "out-of-window":
                        c["lookback"] = 1
                    else:
                        c["runs"][0]["status"] = change
                    stats = first(record)["current"]
                    self.assertEqual(stats["outcomes"]["unknown"], 1)
                    self.assertIsNone(stats["health"])
                    self.assertIsNone(stats["miss_rate"])

    def test_failure_is_reviewable_on_positive_but_cannot_prove_a_quiet_result(self):
        failed = first(case(status="failed"))
        self.assertEqual((failed["priority"], failed["action"]), ("P1", "EXECUTION_FAILED"))
        self.assertEqual(first(case(status="failed", expected="quiet"))["current"]["determined"], 0)
        self.assertEqual(first(case(expected="quiet", delay=190))["current"]["determined"], 0)
        self.assertEqual(first(case(expected="quiet"))["current"]["health"], 100)

    def test_case_counts_once_over_three_runs_and_unchanged_by_trial_recovery(self):
        data = json.loads((ROOT / "examples" / "01 Late arrival.json").read_text(encoding="utf8"))
        record = dict(rule="A", case=data, alerts_complete=True, expected="alert")
        r = result(record)
        summary = r["series"][-1]
        self.assertEqual(
            (summary["total"], summary["events"], summary["search"]["n"], summary["recovered"]),
            (1, 2, 2, 1),
        )
        self.assertEqual(r["evidence"][0]["runs"], 3)
        self.assertEqual(r["evidence"][0]["signals"], ["LATE"])
        self.assertEqual(summary["ingest"]["n"], 0)
        data.pop("trial")
        self.assertEqual(first(record)["current"]["outcomes"], summary["outcomes"])
        data["runs"][1]["alerts"] = None
        self.assertEqual(first(record)["current"]["outcomes"]["unknown"], 1)
        data["runs"][2]["alerts"] = 1
        self.assertEqual(first(record)["current"]["outcomes"]["detected"], 1)

    def test_partial_vendor_result_and_mapped_runs(self):
        data = json.loads((ROOT / "examples" / "14 OpenSearch partial.json").read_text(encoding="utf8"))
        r = first(dict(rule="OP", case=data, alerts_complete=True, expected="alert"))
        self.assertIn("COVERAGE", r["signals"])
        self.assertEqual(r["current"]["outcomes"]["unknown"], 1)

    def test_both_clocks_are_independent_and_invalid_order_is_excluded(self):
        no_receipt = case()
        no_receipt["case"]["rows"][0].pop("ingested")
        no_search = case(1)
        no_search["case"]["rows"][0].pop("available")
        bad = case(2, delay=3)
        bad2 = case(3, delay=-1)
        inverted = case(4)
        inverted["case"]["rows"][0]["ingested"] = "2026-11-05T08:00:00Z"
        r = first(no_receipt, no_search, bad, bad2, inverted)
        s = r["current"]
        self.assertEqual((s["events"], s["invalid"], s["ingest"]["n"], s["search"]["n"]), (5, 3, 1, 1))
        self.assertEqual(s["outcomes"]["unknown"], 4)
        self.assertEqual(s["outcomes"]["missed"], 1)
        self.assertIn("CLOCK", r["signals"])

    def test_unique_window_rows_and_nearest_rank(self):
        data = case()
        run = dict(at="2026-11-01T09:01:00Z", end="2026-11-01T09:01:00Z", status="ok", alerts=0)
        data["case"]["runs"].append(run)
        data["case"]["rows"].append(
            dict(time="2026-11-01T08:55:00Z", available="2026-11-02T09:00:00Z", x="wanted")
        )
        s = first(data)["current"]
        self.assertEqual((s["events"], s["search"]["n"], s["search"]["p95"]), (1, 1, 20))
        self.assertEqual(distribution(range(20, 0, -1)), dict(n=20, p50=10, p95=19))
        self.assertEqual(distribution([]), dict(n=0, p50=None, p95=None))

    def test_reject_mixed_scope_rule_and_related_rule_group(self):
        for field, value in (("scope", "different"), ("rule_id", "not ID"), ("case_id", " ")):
            record = case()
            record["case"][field] = value
            with self.assertRaisesRegex(ValueError, "Observation 1"):
                result(record)
        multi = json.loads((ROOT / "examples" / "15 Shared dependency.json").read_text(encoding="utf8"))
        with self.assertRaisesRegex(ValueError, "Select one rule"):
            result(dict(rule="QR-login", case=multi), scope="LAB-A")

    def test_duplicate_replay_label_trial_and_renamed_snapshot_rejected(self):
        a, b = case(), case()
        b["expected"] = "quiet"
        b["case"].update(case_id="Renamed", trial=25)
        b["case"]["runs"][0]["alerts"] = 1
        with self.assertRaisesRegex(ValueError, "Observation 2. Duplicate case"):
            result(a, b)
        b = case(1)
        b["case"]["case_id"] = a["case"]["case_id"]
        with self.assertRaisesRegex(ValueError, "Duplicate case"):
            result(a, b)
        self.assertEqual(len(result(a, case(profile="qradar"))["rules"]), 2)

    def test_outcome_denominators_separate_unknowns_labels_and_controls(self):
        records = [
            case(),
            case(1, alerts=1),
            case(2, expected="quiet"),
            case(3, expected="quiet", alerts=1),
            case(4, alerts=None),
            case(5, expected="unlabeled"),
        ]
        s = first(*records)["current"]
        self.assertEqual(set(s["outcomes"].values()), {1})
        self.assertEqual((s["total"], s["determined"], s["labeled"], s["miss_base"]), (6, 4, 5, 2))
        self.assertEqual((s["health"], s["miss_rate"]), (40, 50))
        self.assertIsNone(first(case(expected="quiet"))["current"]["miss_rate"])

    def test_replay_budget_shared_across_observations(self):
        a, b = case(), case(1)
        for item in (a, b):
            c = item["case"]
            c["rows"] *= 501
            c["runs"] = [
                dict(at=f"2026-11-04T{i // 60:02}:{i % 60:02}:00Z", end="2026-11-04T00:00:00Z")
                for i in range(250)
            ]
        with self.assertRaisesRegex(ValueError, "Observation 2. Limit all rules"):
            result(a, b)


class DelaySensitivity(TestCase):
    def test_margin_agrees_with_shifted_timestamps_in_first_and_later_windows(self):
        data = case(alerts=1)
        c = data["case"]
        c["threshold"] = 2
        c["rows"] = [dict(c["rows"][0], available=f"2026-11-01T08:59:{sec:02}Z") for sec in (58, 15, 46)]
        c["runs"].append(dict(at="2026-11-01T09:01:00Z", end="2026-11-01T09:01:00Z", status="ok", alerts=1))
        # Threshold row is searchable 14 s before the first execution. A second run adds a minute.
        for expected in (74, 14):
            self.assertEqual(result(data)["evidence"][0]["margin"], expected)
            for shift in (1, 14, 15, 30, 74, 75, 120):
                with self.subTest(expected=expected, shift=shift):
                    simulated = deepcopy(c)
                    for row in simulated["rows"]:
                        row["available"] = (
                            datetime.fromisoformat(row["available"]) + timedelta(seconds=shift)
                        ).isoformat()
                    rule = Case.model_validate(simulated)
                    runs = replay(rule, normalize(rule)[0], rule.lookback)
                    retained = any(run["prediction"] == "MATCH" for run in runs)
                    item = first(data, policy={"test_seconds": shift})
                    self.assertEqual(item["current"]["lost"], int(not retained))
                    self.assertEqual(item["current"]["tested"], 1)
                    self.assertEqual("sensitive" in item["flags"], not retained)
                    self.assertEqual(item["current"]["health"], 100)
                    self.assertEqual(item["current"]["outcomes"]["missed"], 0)
            c["runs"].pop()

    def test_delay_scenario_never_extrapolates_missing_or_contradictory_evidence(self):
        records = [
            case(),
            case(1, alerts=1, expected="quiet"),
            case(2, alerts=1, delay=150),
            case(3, alerts=1, status="failed"),
            case(4, alerts=1),
            case(5, alerts=1),
            case(6, alerts=1),
            case(7, alerts=1, delay=3),
        ]
        records[4]["alerts_complete"] = False
        records[5]["case"]["complete"] = False
        records[6]["case"]["estimate"] = True
        r = result(*records)
        self.assertEqual((r["series"][-1]["lost"], r["series"][-1]["tested"]), (0, 0))
        self.assertTrue(all(e["margin"] is None for e in r["evidence"]))

    def test_mapping_is_respected_for_all_export_formats(self):
        for p in PROFILES_ORDER:
            with self.subTest(profile=p):
                d = case(alerts=1, delay=106, profile=p)
                self.assertEqual(result(d)["evidence"][0]["margin"], 14)
                self.assertEqual(first(d, policy={"test_seconds": 14})["current"]["lost"], 0)
                self.assertEqual(first(d, policy={"test_seconds": 15})["action"], "timing")


class CalendarTests(TestCase):
    def test_boundary_uses_last_run_and_selected_zone(self):
        data = case()
        c = data["case"]
        c["runs"].append(dict(at="2026-12-31T16:00:00Z", end="2026-12-31T16:00:00Z", status="ok", alerts=0))
        self.assertEqual(result(data)["month"], "2026-12")
        r = result(data, zone="HKT")
        self.assertEqual(r["month"], "2027-01")
        self.assertEqual(r["evidence"][0]["date"], "2027-01-01")
        self.assertEqual(
            calendar("2027-01"), ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12", "2027-01"]
        )
        self.assertTrue(all(s["total"] == 0 for s in r["series"][:-1]))

    def test_missing_month_silent_then_inactive_and_no_comparison_to_stale_period(self):
        records = [case(i, m, alerts=1, delay=20 if m == 8 else 90) for i in (0, 1) for m in (8, 10)]
        r = first(*records, month="2026-09")
        self.assertEqual((r["flags"], r["priority"], r["action"]), (["silent"], "P3", "silent"))
        self.assertIsNone(r["current"]["health"])
        self.assertEqual(result(*records, month="2026-12")["rules"], [])
        r = first(*records, policy=dict(min_samples=2))
        self.assertNotIn("drift", r["flags"])
        self.assertIsNone(r["series"][4]["search"]["p95"])

    def test_later_events_do_not_rewrite_earlier_metrics_or_recurrence(self):
        past = [case(i, 9) for i in (0, 1)]
        then = result(*past)
        after = result(*past, case(5, 11), month="2026-09")
        self.assertEqual(then, after)
        self.assertEqual(after["repeated"], 0)
        with self.assertRaisesRegex(ValueError, "Profile"):
            result(*past, profile="sentinel")

    def test_repeated_signal_needs_current_case_same_rule_profile_and_distinct_days(self):
        gap = [case(0, 9), case(1, 10), case(2, 11, day=2), case(3, 11, day=2)]
        r = first(*gap)
        pattern = r["patterns"][0]
        self.assertEqual((pattern["days"], pattern["cases"], pattern["current"]), (3, 4, 2))
        self.assertEqual(len(set(pattern["witnesses"])), 4)
        self.assertEqual(result(*gap[1:], case(5, 8))["repeated"], 0)
        self.assertEqual(result(*gap[:2], case(2, 11, profile="splunk"))["repeated"], 0)
        self.assertEqual(result(*gap[:2], case(3, 10), case(4, 11, alerts=1))["repeated"], 0)
        self.assertEqual(result(*gap, policy={"repeat_days": 4})["repeated"], 0)
        self.assertEqual(result(*gap[::-1])["rules"][0]["patterns"][0]["first"], "2026-09-01")

    def test_comparisons_need_samples_and_matching_configuration(self):
        records = [
            case(i, m, alerts=int(m == 10), delay=20 if m == 10 else 50) for m in (10, 11) for i in range(2)
        ]
        self.assertIn("sparse", first(*records)["flags"])
        opts = dict(min_samples=2, latency_seconds=50)
        r = first(*records, policy=opts)
        self.assertEqual(r["flags"], ["miss", "low", "decline", "drift"])
        records[0]["case"]["threshold"] = 2
        r = first(*records, policy=opts)
        self.assertEqual(r["flags"], ["miss", "configuration", "low"])
        self.assertEqual(r["current"]["over"], 0)

    def test_delay_needs_both_relative_and_absolute_rise(self):
        for old, new, flag in ((60, 90, True), (75, 105, False), (10, 30, False), (60, 89, False)):
            rows = [case(i, m, alerts=1, delay=old if m == 10 else new) for m in (10, 11) for i in (1, 2)]
            self.assertEqual("drift" in first(*rows, policy={"min_samples": 2})["flags"], flag)
        warning = first(case(alerts=1, delay=121), case(1, alerts=1), policy={"min_samples": 2})
        self.assertEqual((warning["flags"], warning["priority"]), (["budget"], "P2"))

    def test_a_separate_failure_or_repeating_gap_cannot_promote_one_miss(self):
        separate = [case(i, status="failed", expected="unlabeled") for i in (1, 2, 3)]
        r = first(case(), *separate)
        self.assertIn("repeat", r["flags"])
        self.assertEqual((r["priority"], r["action"]), ("P2", "NO_ALERT"))

    def test_demo_spans_all_profiles_with_actionable_prevention_before_a_miss(self):
        data = demo_history()
        before = deepcopy(data)
        r = evaluate(Review(history=data))
        self.assertEqual(data, before)
        self.assertEqual(r["profiles"], list(PROFILES_ORDER))
        self.assertTrue(r["synthetic"])
        self.assertEqual((len(r["evidence"]), r["repeated"], r["open"]), (720, 3, 10))
        self.assertEqual([p["outcomes"]["missed"] for p in r["series"]], [1, 1, 2, 2, 4, 6])
        self.assertEqual(
            [item["action"] for item in r["rules"][:3]], ["LATE", "EXECUTION_FAILED", "NO_ALERT"]
        )
        self.assertEqual(r["priorities"], {"P1": 3, "P2": 3, "P3": 4, "clear": 2})
        self.assertEqual((r["series"][-1]["lost"], r["series"][-1]["tested"]), (1, 63))
        e = evaluate(Review(history=data, profile="elastic"))["rules"][0]
        self.assertEqual((e["previous"]["search"]["p95"], e["current"]["search"]["p95"]), (58, 104))
        self.assertEqual((e["current"]["health"], e["flags"], e["priority"]), (100, ["drift"], "P2"))
        self.assertTrue(evaluate(Review(history=starter_history()))["synthetic"])
        self.assertFalse(result(training_case("generic", 11, 0), scope="TRAINING")["synthetic"])
