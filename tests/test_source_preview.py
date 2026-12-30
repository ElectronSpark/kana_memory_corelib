"""Synthetic source tables only. No resource or original files are needed."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest


preview = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_source_preview.py"
))["preview_sources"]


class SourcePreviewTest(unittest.TestCase):
    def setUp(self):
        self.first = dict(name="atlas", version="1", license="A", credit="one",
                          url="https://example.org/map?rev=1#part", verified=True)
        self.second = dict(self.first, version="2", license="B", credit="two",
                           url="https://example.org/map?rev=2#part")

    def test_reordered_repeated_sources_and_groups(self):
        a, b = self.first, self.second
        left = dict(name="maps", sources=[a, b, a])
        right = dict(name="maps", sources=[b, a])
        before = deepcopy([left, right])
        result = preview([left, right, left])
        self.assertEqual(result, preview([right, left]))
        self.assertCountEqual(result["groups"]["maps"], [a, b])
        self.assertIs(result["distributable"], False)
        result["groups"]["maps"][0]["credit"] = "edited"
        self.assertEqual([left, right], before)

    def test_snapshot_before_iterator_reuses_source(self):
        row = self.first
        original = deepcopy(row)

        def groups():
            group = dict(name="early", sources=[row])
            yield group
            row.update(self.second)
            group["name"] = "late"
            yield group

        result = preview(groups())["groups"]
        row.clear()
        self.assertEqual(result["early"], [original])
        self.assertEqual(result["late"], [self.second])

    def test_same_group_rejects_changed_table_in_either_order(self):
        left = dict(name="maps", sources=[self.first])
        right = dict(name="maps", sources=[self.first, self.second])
        for pair in ([left, right], [right, left]):
            with self.assertRaisesRegex(ValueError, "sources"):
                preview(pair)

    def test_license_conflict_in_either_order(self):
        a = dict(name="first", sources=[self.first])
        b = dict(name="second", sources=[dict(self.first, license="B")])
        for pair in ([a, b], [b, a]):
            with self.assertRaisesRegex(ValueError, r"groups\[1\].sources\[0\].license"):
                preview(pair)

    def test_field_diagnostics(self):
        for field, value in (("credit", "  "), ("verified", 1),
                             ("url", "https:///path"), ("url", "https://example.org:bad")):
            with self.subTest(field=field):
                row = dict(self.first, **{field: value})
                with self.assertRaisesRegex(ValueError, r"groups\[0\].sources\[0\]." + field):
                    preview([dict(name="maps", sources=[row])])
        for group in (dict(name="maps"), dict(name="maps", sources=[])):
            with self.assertRaisesRegex(ValueError, r"groups\[0\].sources"):
                preview([group])
