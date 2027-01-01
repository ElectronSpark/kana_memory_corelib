"""Synthetic stage inventories. Identifiers and stage splits are illustrative."""
from pathlib import Path
import runpy
import unittest


audit = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_lesson_counts.py"
))["audit_lesson_counts"]


class LessonCountsTest(unittest.TestCase):
    def test_cards_excluded_and_aggregate_cannot_identify_a_lesson(self):
        rows = [(1, f"card-{i}", "kana_card") for i in range(239)]
        rows.extend((1, str(i), "pronunciation") for i in range(16))
        kinds = (["grammar"] * 109 + ["vocabulary"] * 562
                 + ["expression"] * 53 + ["pronunciation"] * 16)
        rows.extend((2 + i % 6, str(i), kind) for i, kind in enumerate(kinds))
        result = audit(iter(rows))
        self.assertEqual(result["kana_cards"], 239)
        self.assertEqual(result["first_lessons"], 16)
        self.assertEqual(result["later_lessons"], 740)
        self.assertEqual(result["total"], 756)
        self.assertEqual(result["by_kind"], dict(
            grammar=109, vocabulary=562, expression=53, pronunciation=32))
        self.assertEqual(result["alternate_delta"], dict(
            expression=1, pronunciation=-1))
        self.assertIsNone(result["differences"])

    def test_offsetting_changes_are_visible_even_with_identical_totals(self):
        rows = [(2, "a", "expression"), (3, "a", "pronunciation")]
        other = [(3, "a", "expression"), (2, "a", "pronunciation")]
        result = audit(rows, alternate=other)
        self.assertEqual(result["differences"], {
            (2, "a"): ("expression", "pronunciation"),
            (3, "a"): ("pronunciation", "expression"),
        })
        self.assertEqual(audit(rows, alternate=reversed(rows))["differences"], {})

    def test_equal_sizes_do_not_prove_matching_identifiers(self):
        with self.assertRaises(ValueError):
            audit([(2, "a", "grammar")], alternate=[(2, "b", "grammar")])

    def test_ambiguous_or_out_of_scope_entries(self):
        for rows in ([(1, "a", "kana_card"), (1, "a", "pronunciation")],
                     [(2, "a", "kana_card")], [(8, "a", "grammar")],
                     [(True, "a", "pronunciation")], [(3, " ", "grammar")],
                     [(2, "a", "unknown")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                audit(rows)

    def test_partial_inventory_needs_an_explicit_comparison(self):
        rows = [(2, "a", "expression")]
        self.assertIsNone(audit(rows)["alternate_delta"])
        result = audit(rows, alternate=[(2, "a", "pronunciation")])
        self.assertEqual(result["alternate_delta"], dict(
            expression=1, pronunciation=-1))
        self.assertEqual(result["differences"], {
            (2, "a"): ("expression", "pronunciation"),
        })
