"""Synthetic sense evidence for a switch instruction and a replaceable backdrop."""
from pathlib import Path
import runpy
import unittest


assess_senses = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_sense_evidence.py"
))["assess_senses"]

ACTION = ("X", "disconnect-power")
BACKGROUND = ("X", "cross-finish-line")


def observation(key, origin, register, scene, **evidence):
    return dict(form=key[0], sense=key[1], origin=origin, register=register,
                scene=scene, **evidence)


class SenseEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            observation(ACTION, "audio", "spoken", "repair", replacement="required",
                        contrast="literal cutting misleads", value="changes switch state"),
            observation(ACTION, "manual", "written", "shutdown"),
            observation(BACKGROUND, "report", "written", "race", replacement="replaceable",
                        counterexample="changing the sport leaves the instruction intact"),
        ]

    def assess(self, extra=()):
        return assess_senses([ACTION, BACKGROUND], self.rows + list(extra))

    def test_same_form_different_evidence(self):
        result = self.assess()
        action, background = result[ACTION], result[BACKGROUND]
        self.assertEqual(action["frequency"], dict(spoken=1, written=1))
        self.assertEqual(action["scenes"], ["repair", "shutdown"])
        self.assertEqual(action["dependency"], "required")
        self.assertEqual(action["contrast"], ["literal cutting misleads"])
        self.assertEqual(action["value"], ["changes switch state"])
        self.assertEqual(action["gaps"], [])
        self.assertEqual(action["status"], "review")
        self.assertEqual(background["frequency"], dict(spoken=0, written=1))
        self.assertEqual(background["dependency"], "replaceable")
        self.assertEqual(background["counterexamples"], [self.rows[-1]["counterexample"]])
        self.assertTrue({"contrast", "value"} <= set(background["gaps"]))
        self.assertEqual(background["status"], "candidate")

    def test_word_totals_and_copies_cannot_boost_a_sense(self):
        totals = [observation(("X", None), str(i), "spoken", "other") for i in range(20)]
        copies = [dict(self.rows[0], medium="subtitles"), dict(self.rows[2], medium="repost")]
        self.assertEqual(self.assess(totals + copies), self.assess())

    def test_one_question_set_cannot_supply_usage(self):
        rows = [observation(ACTION, "set1", "question", scene)
                for scene in ("repair", "shutdown", "repair")]
        result = assess_senses([ACTION], rows)[ACTION]
        self.assertEqual(result["scenes"], [])
        self.assertEqual(result["frequency"], dict(spoken=0, written=0))
        self.assertEqual(result["dependency"], "unknown")
        self.assertEqual(set(result["gaps"]), {"frequency", "scenes", "dependency", "contrast", "value"})
        self.assertEqual(result["status"], "candidate")

    def test_conflicting_substitution_keeps_counterexample(self):
        contrary = observation(ACTION, "demo", "spoken", "repair",
                               replacement="replaceable", counterexample="icon suffices")
        result = self.assess([contrary])[ACTION]
        self.assertEqual(result["dependency"], "conflict")
        self.assertEqual(result["counterexamples"], ["icon suffices"])
        self.assertEqual(result["status"], "candidate")

    def test_unknown_register_cannot_fill_missing_evidence(self):
        self.rows[0].pop("contrast")
        invalid = observation(ACTION, "unknown", "other", "repair", contrast="unsupported")
        result = self.assess([invalid])[ACTION]
        self.assertIn("contrast", result["gaps"])
        self.assertEqual(result["status"], "candidate")

    def test_conflicting_labels_do_not_create_independent_usage(self):
        for copy in (dict(self.rows[0], register="written"), dict(self.rows[0], scene="new")):
            with self.subTest(copy=copy):
                result = self.assess([copy])[ACTION]
                self.assertEqual(result["scenes"], ["shutdown"])
                self.assertIn("scenes", result["gaps"])
                self.assertEqual(result["status"], "candidate")

    def test_common_need_and_lookup_clues_are_sense_specific(self):
        unseen = ("X", "unobserved")
        result = assess_senses([ACTION, BACKGROUND, unseen], self.rows)
        action = result[ACTION]["purposes"]
        self.assertEqual(set(action), {"common", "direction", "context", "lookup"})
        self.assertEqual(action["common"]["status"], "review")
        self.assertEqual(action["common"]["gaps"], [])
        self.assertIn("direction", action["direction"]["gaps"])
        self.assertIn("replaceable", action["context"]["gaps"])
        background = result[BACKGROUND]["purposes"]
        lookup = background["lookup"]
        self.assertEqual(set(lookup["reasons"]), {"frequency", "replaceable", "counterexample"})
        self.assertEqual(set(lookup["gaps"]), {"contrast", "value"})
        self.assertEqual(lookup["status"], "candidate")
        self.assertIn("required", background["common"]["gaps"])
        for purpose in result[unseen]["purposes"].values():
            self.assertEqual(purpose["reasons"], [])
            self.assertTrue(purpose["gaps"])
            self.assertEqual(purpose["status"], "candidate")

    def test_direction_can_be_supported_within_one_scene(self):
        row = dict(self.rows[0], direction="maintenance")
        result = assess_senses([ACTION], [row, dict(row, medium="subtitles")])[ACTION]
        self.assertEqual(result["directions"], ["maintenance"])
        purposes = result["purposes"]
        self.assertEqual(purposes["direction"]["status"], "review")
        self.assertIn("direction", purposes["direction"]["reasons"])
        self.assertIn("scenes", purposes["common"]["gaps"])
        self.assertEqual(result["status"], "candidate")
        question = dict(row, register="question", origin="set")
        mixed = assess_senses([ACTION], [self.rows[0], question])[ACTION]
        self.assertIn("direction", mixed["purposes"]["direction"]["gaps"])

    def test_context_and_lookup_require_different_evidence(self):
        row = dict(self.rows[2], contrast="finish differs from cut", value="clarifies race order")
        row.pop("counterexample")
        purposes = assess_senses([BACKGROUND], [row])[BACKGROUND]["purposes"]
        self.assertEqual(purposes["context"]["status"], "review")
        self.assertIn("scene", purposes["context"]["reasons"])
        self.assertIn("counterexample", purposes["lookup"]["gaps"])
        row.update(scene="", counterexample="the event can be omitted")
        result = assess_senses([BACKGROUND], [row])[BACKGROUND]
        self.assertEqual(result["purposes"]["lookup"]["status"], "review")
        self.assertIn("scene", result["purposes"]["context"]["gaps"])
        self.assertEqual(result["status"], "candidate")
