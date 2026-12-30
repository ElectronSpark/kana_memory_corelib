"""Synthetic listening dependencies and downstream skill judgments."""
import unittest

from tools.check_skill_evidence import assess_availability, assess_skills


class TaskAvailabilityTest(unittest.TestCase):
    def setUp(self):
        self.tasks = {
            "final": dict(resources=set(), requires={"mix", "read"}),
            "mix": dict(resources={"image"}, requires={"listen", "read"}),
            "listen": dict(resources={"voice"}, requires=set()),
            "read": dict(resources={"subtitle"}, requires=set()),
        }

    def test_missing_internal_voice_invalidates_even_with_external_copy(self):
        self.tasks["listen"]["resources"] = set()
        result = assess_availability(self.tasks, {"voice"}, set(),
                                     {"subtitle", "image", "voice"})
        self.assertEqual(result, dict(status="invalid", missing_files={"voice"},
                                      available=set(), blocked={}))
        restored = assess_availability(self.tasks, {"voice"}, {"voice"},
                                       {"subtitle", "image"})
        self.assertEqual(restored["status"], "ready")
        self.assertEqual(restored["available"], set(self.tasks))

    def test_external_voice_blocks_only_dependents_until_restored(self):
        resources = {"subtitle"}
        first = assess_availability(self.tasks, set(), set(), resources)
        self.assertEqual(first["blocked"], {"listen": {"voice"}, "mix": {"image", "voice"},
                                            "final": {"image", "voice"}})
        resources.add("image")
        partial = assess_availability(self.tasks, set(), set(), resources)
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["available"], {"read"})
        self.assertEqual(partial["blocked"], {k: {"voice"} for k in ("listen", "mix", "final")})
        resources.add("voice")
        ready = assess_availability(self.tasks, set(), set(), resources)
        self.assertEqual(ready["status"], "ready")
        self.assertEqual(ready["available"], set(self.tasks))
        self.assertEqual(ready["blocked"], {})
        self.assertEqual(partial["available"], {"read"})

    def test_blocked_composite_cannot_gain_proof_and_repair_awards_nothing(self):
        row = dict(kind="new", meaning="sense-A", mode="mixed", task_id="final",
                   rule="r", answer="A", cue="voice", answerable=True)
        proof = dict(row, stage="current", qualified=True, attempt="response-A")
        key = ("new", "sense-A", "mixed")
        invalid = assess_skills([row], [proof], available_tasks=set())[key]
        self.assertEqual(invalid["current"], "unanswerable")
        partial = assess_availability(self.tasks, set(), set(), {"image", "subtitle"})
        blocked = assess_skills([row], [proof], available_tasks=partial["available"])[key]
        self.assertEqual(blocked["current"], "unanswerable")
        self.assertEqual(blocked["proofs"], {})
        ready = assess_availability(self.tasks, set(), set(), {"image", "subtitle", "voice"})
        restored = assess_skills([row], [], available_tasks=ready["available"])[key]
        self.assertEqual(restored["current"], "unproven")
        other = assess_skills([row], [dict(proof, task_id="mix")],
                              available_tasks=ready["available"])[key]
        self.assertEqual(other["proofs"], {})
        valid = assess_skills([row], [proof], available_tasks=ready["available"])[key]
        self.assertEqual(valid["proofs"], {"current": "response-A"})
        disabled = assess_skills([dict(row, answerable=False)], [proof],
                                 available_tasks=ready["available"])[key]
        self.assertEqual(disabled["current"], "unanswerable")

    def test_unknown_or_circular_prerequisite_is_rejected(self):
        for dependency in ("missing", "final"):
            with self.subTest(dependency=dependency), self.assertRaises(ValueError):
                self.tasks["listen"]["requires"] = {dependency}
                assess_availability(self.tasks, set(), set(), set())
