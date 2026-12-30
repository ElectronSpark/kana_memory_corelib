"""Retirement audits using synthetic evidence only."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest


audit_retirements = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_question_impact.py"
))["audit_retirements"]


class RetirementTest(unittest.TestCase):
    def setUp(self):
        self.old = dict(meaning="sense-A", mode="read", answer="accept-A",
                        dependencies="rule-A", explanation="explain-A",
                        cue="text", revision="r1", context="scene-A")
        self.previous = {"old": self.old}
        self.current = {"new": dict(self.old, cue="audio", revision="r2")}
        self.actions = {"old": dict(kind="replace", successors={"new"}, revision="r2")}

    def audit(self):
        snapshot = deepcopy(self.previous)
        result = audit_retirements(self.previous, self.current, self.actions, revision="r2")
        self.assertEqual(self.previous, snapshot)
        return result

    def assert_review(self):
        result = self.audit()
        self.assertEqual(set(result["review"]), {"old"})
        self.assertEqual(result["confirmed"], {})
        self.assertEqual(result["separate"], set())

    def test_only_declared_successor_counts_even_when_another_matches_the_cue(self):
        self.current["other"] = dict(self.old, revision="r2")
        result = self.audit()
        self.assertEqual(result["confirmed"], {"old": "new"})
        self.assertEqual(result["review"], {})
        self.assertEqual(result["separate"], set())

    def test_no_unique_explicit_successor(self):
        for successors in (set(), {"missing"}, {"new", "other"}):
            with self.subTest(successors=successors):
                self.current["other"] = self.current["new"].copy()
                self.actions["old"]["successors"] = successors
                self.assert_review()

    def test_old_id_still_practicable(self):
        self.current["old"] = dict(self.old, revision="r2")
        self.assert_review()

    def test_revision_must_match_on_action_and_successor(self):
        for row in (self.actions["old"], self.current["new"]):
            for revision in ("r1", " ", None):
                with self.subTest(row=row, revision=revision):
                    row["revision"] = revision
                    self.assert_review()
            row["revision"] = "r2"

    def test_required_evidence_on_both_sides(self):
        for field in ("meaning", "mode", "answer", "dependencies", "explanation"):
            for side, row in (("previous", self.old), ("current", self.current["new"])):
                original = row.pop(field)
                with self.subTest(side=side, field=field, missing=True):
                    self.assert_review()
                for value in (" ", 1, "different"):
                    with self.subTest(side=side, field=field, value=value):
                        row[field] = value
                        self.assert_review()
                row[field] = original

    def test_split_and_withdraw_are_separate(self):
        self.previous["removed"] = self.old.copy()
        self.current["other"] = self.current["new"].copy()
        self.actions = {
            "old": dict(kind="split", successors={"new", "other"}, revision="r2"),
            "removed": dict(kind="withdraw", successors=set(), revision="r2"),
        }
        result = self.audit()
        self.assertEqual(result["separate"], {"old", "removed"})
        self.assertEqual(result["confirmed"], {})
        self.assertEqual(result["review"], {})

    def test_shared_successor_is_scoped_to_action_revision(self):
        self.previous["second"] = self.old.copy()
        self.actions["second"] = self.actions["old"].copy()
        result = self.audit()
        self.assertEqual(set(result["review"]), {"old", "second"})
        self.assertEqual(result["confirmed"], {})
        self.actions["second"]["revision"] = "r1"
        result = self.audit()
        self.assertEqual(set(result["review"]), {"second"})
        self.assertEqual(result["confirmed"], {"old": "new"})

    def test_successor_also_retiring_in_this_revision(self):
        self.previous["new"] = self.old.copy()
        self.actions["new"] = dict(kind="withdraw", successors=set(), revision="r2")
        result = self.audit()
        self.assertIn("old", result["review"])
        self.assertEqual(result["confirmed"], {})

    def test_boolean_does_not_reference_integer_question(self):
        self.current[1] = self.current.pop("new")
        self.actions["old"]["successors"] = {True}
        self.assert_review()
