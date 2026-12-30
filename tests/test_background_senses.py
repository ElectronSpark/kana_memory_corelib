"""Synthetic mainline dependencies and verified attempt references."""
import unittest

from tools.check_background_senses import assess_background_senses


class BackgroundSensesTest(unittest.TestCase):
    def setUp(self):
        self.skipped = {f"s{i}" for i in range(8, 16)}
        self.need = dict(section="s8", form="X", sense="state", mode="read",
                         task_id="later", replacement="required")
        self.key = ("X", "state", "read", "later")
        self.proof = dict(form="X", sense="state", mode="read", task_id="later",
                          track="main", qualified=True, attempt="a")

    def test_only_skipped_reading_and_listening_dependencies(self):
        rows = [self.need, dict(self.need, section="s7", sense="other"),
                dict(self.need, mode="grammar"),
                dict(self.need, section="s15", mode="listen", replacement="replaceable")]
        result = assess_background_senses(self.skipped, rows, [self.proof])
        self.assertEqual(result, {
            self.key: dict(sections={"s8"}, actions={"supplement", "skip"}, proofs={"a"}),
            ("X", "state", "listen", "later"): dict(
                sections={"s15"}, actions={"supplement", "replace", "skip"}, proofs=set()),
        })

    def test_same_form_or_specialty_cannot_supply_mainline_proof(self):
        changes = [dict(sense="other"), dict(form="Y"), dict(mode="listen"),
                   dict(task_id="elsewhere"), dict(track="specialty"), dict(track=""),
                   dict(qualified=1), dict(attempt=" "), dict(answerable=False)]
        evidence = [dict(self.proof, **change) for change in changes]
        result = assess_background_senses(self.skipped, [self.need], evidence)
        self.assertEqual(result[self.key]["proofs"], set())

    def test_return_trip_preserves_one_attempt_and_all_source_sections(self):
        other = dict(self.need, section="s9", replacement="replaceable")
        for rows in ([other, self.need], [self.need, other]):
            with self.subTest(rows=rows):
                result = assess_background_senses(self.skipped, rows, [self.proof] * 2)
                self.assertEqual(result, {
                    self.key: dict(sections={"s8", "s9"}, actions={"supplement", "skip"},
                                   proofs={"a"}),
                })

    def test_ten_optional_senses_across_both_modes(self):
        rows = [dict(self.need, section=f"s{8 + i % 8}", sense=f"sense{i}", mode=mode)
                for i in range(10) for mode in ("read", "listen")]
        result = assess_background_senses(self.skipped, rows, [])
        self.assertEqual(len(result), 20)
        self.assertEqual(len({key[:2] for key in result}), 10)
        self.assertTrue(all("skip" in item["actions"] and not item["proofs"]
                            for item in result.values()))

    def test_missing_sense_cannot_fall_back_to_form(self):
        with self.assertRaises(ValueError):
            assess_background_senses(self.skipped, [dict(self.need, sense="")], [self.proof])
