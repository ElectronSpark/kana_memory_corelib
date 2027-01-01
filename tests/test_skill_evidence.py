"""Synthetic checks for independent skill and stage evidence."""
from pathlib import Path
import runpy
import unittest


assess_skills = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_skill_evidence.py"
))["assess_skills"]


class SkillEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.read = dict(kind="new", meaning="sense-A", mode="read", answer="accept-A",
                         cue="text", rule="reading-rule-v1", answerable=True)
        self.proof = dict(self.read, stage="current", attempt="response-A", qualified=True)
        self.key = ("new", "sense-A", "read")

    def test_same_target_distinguishes_missing_rule_and_unavailable_task(self):
        listen = dict(self.read, mode="listen", cue="audio", rule="listen-rule",
                      answerable=False)
        spell = dict(self.read, mode="spell", cue="dictation", answer="typed-A")
        del spell["rule"]
        result = assess_skills([self.read, listen, spell], [self.proof])
        read = result[self.key]
        self.assertEqual(read["current"], "qualified")
        self.assertEqual(read["proofs"], {"current": "response-A"})
        for field in ("rule", "answer", "cue"):
            self.assertEqual(read[field], self.read[field])
        self.assertEqual(result["new", "sense-A", "listen"]["current"], "unanswerable")
        self.assertEqual(result["new", "sense-A", "spell"]["current"], "no_rule")

    def test_every_context_field_and_formal_verdict_must_match(self):
        for field, value in dict(mode="listen", meaning="sense-B", answer="accept-B",
                                 cue="with-hints", rule="reading-rule-v0", attempt=" ",
                                 qualified=1, stage="review", kind="due").items():
            with self.subTest(field=field):
                other = dict(self.proof, **{field: value})
                row = assess_skills([self.read], [other])[self.key]
                self.assertEqual(row["current"], "unproven")
                self.assertEqual(row["proofs"], {})

    def test_task_identity_without_availability_inventory(self):
        task = dict(self.read, task_id="new-task")
        old = dict(self.proof, task_id="old-task")
        valid = dict(self.proof, task_id="new-task", attempt="response-B")
        for requirement, proof in ((task, old), (task, self.proof), (self.read, old)):
            with self.subTest(task=requirement.get("task_id"), proof=proof.get("task_id")):
                row = assess_skills([requirement], [proof])[self.key]
                self.assertEqual(row["current"], "unproven")
                self.assertEqual(row["proofs"], {})
        row = assess_skills([task], [old, valid])[self.key]
        self.assertEqual(row["proofs"], {"current": "response-B"})
        self.assertEqual(assess_skills([self.read], [self.proof])[self.key]["proofs"],
                         {"current": "response-A"})

    def test_explicit_invalid_task_id_is_not_an_omitted_id(self):
        for value in (None, " ", 1):
            with self.subTest(value=value):
                task = dict(self.read, task_id=value)
                proof = dict(self.proof, task_id=value)
                row = assess_skills([task], [proof])[self.key]
                self.assertEqual(row["current"], "unknown")
                self.assertEqual(row["proofs"], {})
                self.assertEqual(assess_skills([self.read], [proof])[self.key]["proofs"], {})

    def test_incomplete_requirements_cannot_be_repaired_by_a_verdict(self):
        for field, status in (("rule", "no_rule"), ("answer", "unknown"),
                              ("cue", "unknown"), ("answerable", "unknown")):
            with self.subTest(field=field):
                partial = self.read.copy()
                del partial[field]
                row = assess_skills([partial], [self.proof])[self.key]
                self.assertEqual(row["current"], status)
                self.assertEqual(row["proofs"], {})

    def test_due_review_and_each_stage_need_separate_support(self):
        due = dict(self.read, kind="due")
        review = dict(self.proof, kind="due", stage="long_term", attempt="review-B")
        transfer = dict(self.proof, stage="transfer", attempt="transfer-C")
        rows = assess_skills([self.read, due], [review, transfer])
        new_row = rows[self.key]
        due_row = rows["due", "sense-A", "read"]
        self.assertEqual(new_row["proofs"], {"transfer": "transfer-C"})
        self.assertEqual(due_row["proofs"], {"long_term": "review-B"})
        self.assertEqual(new_row["long_term"], "unproven")
        self.assertEqual(due_row["transfer"], "unproven")
        for row in (new_row, due_row):
            self.assertEqual(row["current"], "unproven")

    def test_legacy_and_self_report_fields_have_no_effect(self):
        flags = dict(stopped=True, daily_count=12, course_complete=True,
                     self_assessed=True, review_stage="long_term")
        item = dict(self.read, **flags)
        rows = assess_skills([item], [item] * 12)
        self.assertEqual(rows[self.key]["proofs"], {})
        self.assertEqual(rows[self.key]["current"], "unproven")
        self.assertEqual(assess_skills([item], [self.proof])[self.key]["current"],
                         "qualified")

    def test_reading_does_not_cover_other_answerable_modes(self):
        tasks = [dict(self.read, mode=mode) for mode in ("read", "listen", "spell")]
        rows = assess_skills(tasks, [self.proof])
        for mode in ("listen", "spell"):
            row = rows["new", "sense-A", mode]
            self.assertEqual(row["current"], "unproven")
            self.assertEqual(row["proofs"], {})

    def test_conflicting_requirements_cannot_silently_replace_a_rule(self):
        with self.assertRaises(ValueError):
            assess_skills([self.read, dict(self.read, rule="another-rule")], [])
