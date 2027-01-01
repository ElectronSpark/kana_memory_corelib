"""Synthetic evidence for short tasks after a cue-only revision."""
from pathlib import Path
import runpy
import unittest


plan_cue_recheck = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_question_impact.py"
))["plan_cue_recheck"]


class CueRecheckTest(unittest.TestCase):
    def setUp(self):
        audio = dict(meaning="sense-A", mode="listen", answer="accept-A",
                     cue="contrast-1", example="original", prompt="clip-one",
                     hints=set(), explanation="compare contrast-2")
        text = dict(audio, mode="read", cue="written", prompt="text-one")
        self.previous = {"audio": audio, "text": text}
        self.current = {"text": dict(text, file="other", line=3),
                        "audio": dict(audio, cue="contrast-2")}
        self.alt = dict(self.current["audio"], example="fresh", prompt="clip-two",
                        explanation="contrast-2 in clip-two")

    def plan(self, *alternatives, key="audio", revealed=frozenset({"original"})):
        return plan_cue_recheck(self.previous, self.current, key, revealed, alternatives)

    def test_only_audio_needs_a_task_and_explanation_stays_out_of_prompt(self):
        self.assertEqual(self.plan(self.alt, key="text"), {"status": "skip"})
        expected = dict(status="ready", task=dict(example="fresh", prompt="clip-two"),
                        on_failure=self.alt["explanation"])
        for _ in range(2):
            self.assertEqual(self.plan(self.alt), expected)
        self.assertEqual(self.plan(revealed=set())["task"]["example"], "original")

    def test_revealed_or_answer_bearing_examples_are_excluded(self):
        for change in (dict(example="original", prompt="clip-old"), dict(prompt="clip-one"),
                       dict(hints={"accept-A"}), dict(prompt="clip-two accept-A"),
                       dict(mode="read"), dict(cue="contrast-1"),
                       dict(meaning="sense-B"), dict(answer="accept-B")):
            with self.subTest(change=change):
                bad = dict(self.alt, **change)
                self.assertEqual(self.plan(bad), {"status": "review"})
                self.assertEqual(self.plan(bad, self.alt)["task"]["prompt"], "clip-two")
        self.assertEqual(self.plan(self.alt, revealed={"original", "fresh"}),
                         {"status": "review"})

    def test_incomplete_evidence_cannot_prove_a_safe_substitution(self):
        self.assertEqual(self.plan(), {"status": "review"})
        for field in ("example", "prompt", "explanation", "hints"):
            with self.subTest(field=field):
                partial = self.alt.copy()
                del partial[field]
                self.assertEqual(self.plan(partial), {"status": "review"})
        del self.previous["audio"]["answer"]
        self.assertEqual(self.plan(self.alt), {"status": "review"})

    def test_old_prompt_remains_exposed_after_example_replacement(self):
        self.current["audio"].update(example="replacement", prompt="clip-one")
        self.assertEqual(self.plan(), {"status": "review"})
        self.assertEqual(self.plan(self.alt)["task"]["example"], "fresh")

    def test_changed_meaning_is_outside_cue_only_planning(self):
        self.current["audio"]["meaning"] = "sense-B"
        self.assertEqual(self.plan(self.alt), {"status": "review"})

    def test_reused_prompt_from_revealed_reading_example(self):
        for edition in (self.previous, self.current):
            edition["text"]["example"] = "read-example"
        reused = dict(self.alt, prompt="ＴＥＸＴ- One")
        self.assertEqual(self.plan(reused, revealed={"original", "read-example"}),
                         {"status": "review"})
        self.assertEqual(self.plan(dict(self.alt, prompt="ＡＣＣＥＰＴ- A")),
                         {"status": "review"})

    def test_revealed_subtitle_in_alternatives_blocks_reused_listening_prompt(self):
        subtitle = dict(self.alt, mode="read", example="subtitle", prompt="ＣＬＩＰ- Two")
        safe = dict(self.alt, example="unseen", prompt="clip-three",
                    explanation="contrast-2 in clip-three")
        for rows in ((subtitle, self.alt), (self.alt, subtitle)):
            with self.subTest(first=rows[0]["mode"]):
                args = self.previous, self.current, "audio", {"original", "subtitle"}
                self.assertEqual(plan_cue_recheck(*args, iter(rows)), {"status": "review"})
                self.assertEqual(plan_cue_recheck(*args, iter((*rows, safe))), dict(
                    status="ready", task=dict(example="unseen", prompt="clip-three"),
                    on_failure=safe["explanation"]))

    def test_bound_subtitle_also_exposes_each_alternative_prompt(self):
        for edition in (self.previous, self.current):
            edition["text"]["example"] = "subtitle"
        revealed = {"original", "subtitle"}
        first = dict(self.alt, mode="read", example="subtitle", prompt="other-text")
        second = dict(first, prompt="ＣＬＩＰ- Two")
        safe = dict(self.alt, example="unseen", prompt="clip-three", explanation="compare clip-three")
        self.assertEqual(self.plan(self.alt, first, revealed=revealed)["status"], "ready")
        for rows in ((first, self.alt, second), (second, self.alt, first)):
            with self.subTest(first_prompt=rows[0]["prompt"]):
                self.assertEqual(self.plan(*rows, revealed=revealed), {"status": "review"})
                result = self.plan(*rows, safe, revealed=revealed)
                self.assertEqual(result["task"]["example"], "unseen")
