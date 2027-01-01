"""Cross-edition comparisons using synthetic evidence only."""
from pathlib import Path
import runpy
import unittest


impact = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_question_impact.py"
))
compare_questions = impact["compare_questions"]
plan_cue_recheck = impact["plan_cue_recheck"]


class QuestionImpactTest(unittest.TestCase):
    def setUp(self):
        self.item = dict(meaning="sense-A", mode="read-to-meaning",
                         answer="accept-A", cue="text-only")

    def test_relocation_and_file_changes_do_not_mask_semantic_changes(self):
        old = dict(self.item, line=4, file="a", label="old")
        moved = dict(old, line=9, file="b", label="new")
        current = {
            "moved": moved,
            "reused": dict(moved, meaning="sense-B"),
            "listening": dict(old, mode="listen-to-meaning", cue="audio-only"),
            "grading": dict(old, answer="accept-A-or-B"),
            "hint": dict(old, cue="text-with-reading"),
        }
        result = compare_questions(dict.fromkeys(current, old), current)
        self.assertEqual(result["unchanged"], {"moved"})
        self.assertEqual(result["changed"], {"reused", "listening", "grading", "hint"})
        self.assertEqual(result["reasons"], {
            "reused": {"meaning"}, "listening": {"mode", "cue"},
            "grading": {"answer"}, "hint": {"cue"},
        })

    def test_voice_change_requires_evidence_of_what_was_audible(self):
        old = dict(self.item, mode="listen", cue="spoken-A", voice="v1")
        new = dict(old, voice="v2")
        current = {
            1: new, 2: dict(new, cue="spoken-B"), 3: dict(new, cue=None),
            4: dict(new, cue=" ", answer="accept-B"), 5: dict(new, cue=" "),
        }
        previous = dict.fromkeys(current, old)
        previous[5] = current[5]
        result = compare_questions(previous, current)
        self.assertEqual(result["unchanged"], {1})
        self.assertEqual(result["review"], {3, 5})
        self.assertEqual(result["changed"], {2, 4})
        self.assertEqual(result["reasons"], {2: {"cue"}, 4: {"answer"}})

    def test_reply_alone_cannot_replace_the_exchange_for_the_same_target(self):
        full = dict(self.item, mode="listen", cue="spoken-A", example="dialogue",
                    prompt="request + reply")
        old = {1: full}
        self.assertEqual(plan_cue_recheck(old, old, 1, set(), ()), {"status": "skip"})
        for cue in ("spoken-A", "spoken-B"):
            with self.subTest(cue=cue):
                short = {1: dict(full, prompt="reply", cue=cue, hints=set(),
                                 explanation="reply only")}
                reasons = {"prompt"} if cue == full["cue"] else {"prompt", "cue"}
                self.assertEqual(compare_questions(old, short)["reasons"], {1: reasons})
                self.assertEqual(plan_cue_recheck(old, short, 1, set(), ()),
                                 {"status": "review"})

    def test_missing_listening_prompt_requires_review(self):
        row = dict(self.item, mode="listen-to-meaning", cue="spoken-A", example="dialogue")
        full = {1: dict(row, prompt="request + reply")}
        for partial in ({1: row}, {1: dict(row, prompt=" ")}):
            for old, new in ((full, partial), (partial, full)):
                self.assertEqual(compare_questions(old, new)["review"], {1})
                self.assertEqual(plan_cue_recheck(old, new, 1, set(), ()), {"status": "review"})
            self.assertEqual(plan_cue_recheck(partial, partial, 1, set(), ()),
                             {"status": "review"})

    def test_incomplete_old_evidence_and_distinct_ids(self):
        partial = self.item.copy()
        del partial["mode"]
        result = compare_questions({"old": self.item, "same": partial},
                                   {"new": self.item, "same": self.item})
        self.assertEqual(result["review"], {"same"})
        self.assertEqual(result["removed"], {"old"})
        self.assertEqual(result["added"], {"new"})
        self.assertEqual(result["unchanged"], set())
        self.assertEqual(result["changed"], set())
