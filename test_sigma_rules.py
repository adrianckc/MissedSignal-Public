"""A strict YAML path alongside the unchanged legacy literal JSON selection."""

from unittest import TestCase
from unittest.mock import patch
from benchmark import apply_version
from corpus import CLOCKS, encode, scenarios
from engine import analyze, Case
from sigma_rules import compile_rule

RULE = """title: Sign-in activity
logsource:
    category: authentication
detection:
    failed:
        outcome: [FAILURE, denied]
    web:
        app|startswith: por
        app|endswith: TAL
        app|contains|all: [or, ta]
    approved:
        authorized_test: 'yes'
    condition: failed and (web or not approved)
"""


class SigmaTest(TestCase):
    def test_yaml_replay_is_identical_across_real_adapter_paths(self):
        sample = next(scenarios())["case"]
        for profile in CLOCKS:
            with self.subTest(profile=profile):
                data = dict(encode(sample, profile), sigma_yaml=RULE, threshold=2)
                report = analyze(data)
                self.assertEqual(report["runs"][0]["matched"], ["E0", "E1"])
                self.assertEqual(report["runs"][0]["other"], ["S"])
                self.assertEqual(report["runs"][0]["prediction"], "MATCH")
                self.assertFalse(Case.model_validate(data).match)

    def test_unknowns_do_not_turn_negative_filters_into_a_match(self):
        rule = compile_rule(RULE)

        def result(**row):
            return rule.classify(row.get)

        self.assertEqual(result(outcome="denied", app="lab"), (False, ["authorized_test"]))
        self.assertEqual(result(outcome="denied", app="PORTAL"), (False, []))
        self.assertEqual(result(outcome="success"), (True, []))
        self.assertEqual(result(outcome="denied", app="lab", authorized_test="YES"), (True, []))
        self.assertEqual(result(outcome="denied", app=["portal"], authorized_test="yes"), (False, ["app"]))
        self.assertEqual(result(outcome="denied", app="port", authorized_test="yes"), (True, []))
        self.assertEqual(result(outcome="denied", app="Lab", authorized_test="No"), (False, []))

    def test_condition_precedence_mapping_and_integer_literals(self):
        source = RULE.replace("failed and (web or not approved)", "failed or web and not approved")
        rule = compile_rule(source.replace("[FAILURE, denied]", "4625"))
        self.assertEqual(rule.classify({"outcome": 4625, "authorized_test": "yes"}.get), (False, []))
        data = next(scenarios())["case"]
        data["mapping"] = {"outcome": "nested.result"}
        data["rows"][0]["nested"] = {"result": "failure"}
        report = analyze(dict(data, sigma_yaml=RULE))
        self.assertEqual(report["runs"][0]["matched"], ["E0"])
        self.assertEqual(report["runs"][0]["missing"], ["E1", "S"])

    def test_reject_instead_of_guessing(self):
        for bad in (
            "field|re: thing",
            "field|all: value",
            "field: [a, true]",
            "field: null",
            "field: 'a*'",
            "field: '%x%'",
            "field: 012",
            "field: [a, [b]]",
            "field: {}",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_rule(RULE.replace("outcome: [FAILURE, denied]", bad))
        for condition in (
            "any",
            "failed",
            "1 of them",
            "all of sel*",
            "failed or",
            ")",
            "failed and not (web or approved",
            "failed and web | count() > 1",
        ):
            with self.subTest(condition=condition), self.assertRaises(ValueError):
                compile_rule(RULE.replace("failed and (web or not approved)", condition))

    def test_no_yaml_object_construction_or_ambiguous_documents(self):
        for extra in (
            "---\n" + RULE,
            "title: duplicate",
            "license: &alias foo",
            "name: *alias",
            "tags: !!seq [foo]",
            "author: !!python/object/apply:os.system ['test']",
            "name: bad\nname: again",
            "tags: " + "[" * 1200 + "]" * 1200,
            "#" * 33000,
            "filter: {condition: selection}",
            "name: {<<: {a: b}}",
            "date: 2025-02-29",
        ):
            with self.subTest(extra=extra[:20]), patch("os.system") as cmd:
                with self.assertRaises(ValueError):
                    compile_rule(RULE + extra)
                cmd.assert_not_called()

    def test_legacy_rule_sources_are_mutually_exclusive(self):
        case = dict(next(scenarios())["case"], sigma_yaml=RULE)
        for conflict in ({"match": {"result": "success"}}, {"sigma": {"detection": {}}}):
            with self.assertRaises(ValueError):
                analyze({**case, **conflict})
        replacement = apply_version(case, dict(name="x", match={"app": "portal"}, lookback=5, threshold=1))
        self.assertNotIn("sigma_yaml", replacement)
        self.assertEqual(analyze(replacement)["runs"][0]["prediction"], "MATCH")
