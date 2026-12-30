"""Synthetic homographs for the in-memory sense preview."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest


module = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_sense_evidence.py"
))
preview = module["preview_sense_change"]
TARGET = ("X", "first")


class SensePreviewTest(unittest.TestCase):
    def setUp(self):
        row = dict(form="X", reading="R", sense="first", origin="source",
                   register="spoken", scene="context", direction="field",
                   contrast="old", approved=False)
        self.host = [row, dict(row, sense="second")]
        self.previous = deepcopy(self.host)
        self.candidate = deepcopy(self.host)
        self.candidate[0]["contrast"] = "new"

    def check_preview(self, *, reject=False, directions=frozenset({"field"})):
        inputs = self.host, self.previous, self.candidate
        original = deepcopy(inputs)
        if reject:
            with self.assertRaises(ValueError):
                preview(*inputs, target=TARGET, open_directions=directions)
        else:
            result = preview(*inputs, target=TARGET, open_directions=directions)
            self.assertEqual(result, module["assess_senses"]([TARGET], self.candidate))
            self.assertEqual(result[TARGET]["contrast"], ["new"])
            result[TARGET]["contrast"].clear()
        self.assertEqual(inputs, original)

    def test_only_target_is_returned(self):
        self.check_preview()

    def test_only_sense_differs_from_baseline(self):
        self.candidate = deepcopy(self.previous)
        self.candidate[0]["sense"] = "second"
        self.check_preview(reject=True)

    def test_valid_edit_cannot_hide_last_row_change(self):
        for change in (dict(scene="other"), dict(contrast="new"), dict(sense="first")):
            with self.subTest(change=change):
                self.candidate[1] = dict(self.previous[1], **change)
                self.check_preview(reject=True)

    def test_stale_host(self):
        self.host[1]["scene"] = "later"
        self.check_preview(reject=True)

    def test_direction_and_approval_are_protected(self):
        self.check_preview(reject=True, directions={"other"})
        self.check_preview(reject=True, directions=set())
        self.candidate[0]["approved"] = True
        self.check_preview(reject=True)

    def test_integer_cannot_stand_in_for_approval(self):
        for rows in (self.previous, self.candidate):
            with self.subTest(snapshot=rows):
                rows[0]["approved"] = 0
                self.check_preview(reject=True)
                rows[0]["approved"] = False

    def test_nested_approval_type_in_other_sense(self):
        for rows in (self.host, self.previous, self.candidate):
            rows[1]["metadata"] = {"approved": False, "checks": [{"approved": False}]}
        self.check_preview()
        for rows, reason in ((self.previous, "Stale observation snapshot"),
                             (self.candidate, "outside the requested sense")):
            metadata = rows[1]["metadata"]
            for flag in (metadata, metadata["checks"][0]):
                with self.subTest(reason=reason, nested_list=flag is not metadata):
                    flag["approved"] = 0
                    inputs = self.host, self.previous, self.candidate
                    before = repr(inputs)
                    with self.assertRaisesRegex(ValueError, reason):
                        preview(*inputs, target=TARGET, open_directions={"field"})
                    self.assertEqual(repr(inputs), before)
                    flag["approved"] = False

    def test_tuple_element_type_in_other_sense(self):
        inputs = self.host, self.previous, self.candidate
        for rows in inputs:
            rows[1]["checks"] = (False, 1)
        self.check_preview()
        for rows, checks, reason in (
                (self.candidate, (0, 1), "outside the requested sense"),
                (self.previous, (False, 1.0), "Stale observation snapshot")):
            with self.subTest(reason=reason):
                rows[1]["checks"] = checks
                before = repr(inputs)
                with self.assertRaisesRegex(ValueError, reason):
                    preview(*inputs, target=TARGET, open_directions={"field"})
                self.assertEqual(repr(inputs), before)
                rows[1]["checks"] = (False, 1)
