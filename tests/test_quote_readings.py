"""Synthetic checks for occurrence-specific quote readings."""
from pathlib import Path
import runpy
import unittest


audit = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_quote_readings.py"
))["audit_quote_readings"]


class QuoteReadingsTest(unittest.TestCase):
    def test_same_field_none_partial_complete(self):
        key = ("L1", "v2", "note")
        fields = {key: "「具体的な」・「具体的に」"}
        first = (key, 1, "具体的", "ぐたいてき")
        second = (key, 8, "具体的", "ぐたいてき")
        targets = [first, second]
        for existing in ([], [first], [second], targets):
            with self.subTest(existing=existing):
                result = audit(fields, targets, existing)
                self.assertEqual(result["missing"], set(targets) - set(existing))
                self.assertEqual(result["matched"], set(existing))
                self.assertFalse(result["conflicts"])

    def test_partial_word_duplicate_wrong_reading_and_cross_word(self):
        key = ("L1", "v2", "note")
        fields = {key: "具体的な例"}
        target = (key, 0, "具体的", "ぐたいてき")
        for existing in ([(key, 0, "具体", "ぐたい")], [target, target],
                         [(key, 0, "具体的", "ぐたい")],
                         [(key, 2, "的な例", "てきなれい")]):
            with self.subTest(existing=existing):
                result = audit(fields, [target], existing)
                self.assertEqual(result["conflicts"], set(existing))
                self.assertFalse(result["missing"] | result["matched"])

    def test_identical_readings_are_scoped_to_each_field(self):
        fields = {(lesson, edition, field): "山さん"
                  for lesson in ("A", "B", "C")
                  for edition in ("v1", "v2")
                  for field in ("note", "example")}
        targets = [(key, 0, "山", "やま") for key in fields]
        result = audit(fields, targets, targets[:1])
        self.assertEqual(result["missing"], set(targets[1:]))
        self.assertEqual(result["matched"], {targets[0]})

    def test_touching_ranges_and_plain_suffix(self):
        key = ("L1", "v2", "note")
        fields = {key: "山川を見ます"}
        mountain = (key, 0, "山", "やま")
        river = (key, 1, "川", "かわ")
        verb = (key, 3, "見", "み")
        result = audit(fields, [river, verb], [mountain])
        self.assertEqual(result["missing"], {river, verb})
        self.assertFalse(result["conflicts"])
        joined = (key, 0, "山川", "やまかわ")
        result = audit(fields, [river, verb, mountain], [joined, mountain])
        self.assertEqual(result["conflicts"], {joined, mountain})
        self.assertEqual(result["missing"], {verb})
        self.assertFalse(result["matched"])

    def test_stale_surface_and_overlapping_targets_fail(self):
        key = ("L1", "v2", "note")
        fields = {key: "具体的"}
        target = (key, 0, "具体的", "ぐたいてき")
        stale = (key, 1, "具体", "ぐたい")
        with self.assertRaises(ValueError):
            audit(fields, [target], [stale])
        with self.assertRaises(ValueError):
            audit(fields, [target, (key, 0, "具体", "ぐたい")], [])
