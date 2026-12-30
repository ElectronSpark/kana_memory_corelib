"""Synthetic section ownership and identifier counts."""
from pathlib import Path
import runpy
import unittest


checks = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_section_counts.py"
))


class SectionCountsTest(unittest.TestCase):
    def test_outline_difference_preserves_numbered_sections(self):
        sizes = [17, 21, 22, 22, 22, 20]
        units = [5, 5, 6, 6, 6, 6]
        sections = [
            (volume, str(index % count), str(index // count), True)
            for volume, (size, count) in enumerate(zip(sizes, units), 1)
            for index in range(size)
        ]
        result = checks["audit_sections"](sections, [], declared_total=116)
        self.assertEqual(result["by_volume"], dict(enumerate(sizes, 1)))
        self.assertEqual(sum(result["unit_counts"].values()), 34)
        self.assertEqual((result["total"], result["delta"]), (124, 8))

    def test_repeated_foreign_reference_does_not_create_local_lesson(self):
        sections = [(3, "15", "2", True), (5, "1", "1", True),
                    (5, "1", "2", False)]
        foreign = (5, 3, "15", "2")
        extension = (5, 5, "1", "2")
        missing = (5, 5, "15", "2")
        refs = [foreign, foreign, extension, missing, (3, 3, "15", "2")]
        result = checks["audit_sections"](sections, refs, declared_total=2)
        self.assertEqual(result["by_volume"], {3: 1, 5: 1})
        self.assertEqual(result["cross_volume"], {foreign})
        self.assertEqual(result["duplicates"], {foreign})
        self.assertEqual(result["unbuilt"], {extension})
        self.assertEqual(result["unknown"], {missing})

    def test_three_volume_identifier_is_shared_once(self):
        rows = [(1, str(i)) for i in range(1805)]
        rows.extend((2, str(i)) for i in range(242))
        rows.extend((3, str(i)) for i in range(36))
        rows.extend((5, f"local-{i}") for i in range(306))
        rows.append((5, "local-0"))
        result = checks["audit_identifiers"](rows)
        self.assertEqual(result["by_volume"][5], 306)
        self.assertEqual(result["within_total"], 2389)
        self.assertEqual(result["shared"], {str(i) for i in range(242)})
        self.assertEqual(result["unique_total"], 2111)

    def test_fifth_volume_has_one_foreign_item_among_307_references(self):
        sections = [(3, "15", "2", True), (5, "1", "1", True)]
        foreign = (5, 3, "15", "2")
        bindings = [((5, 5, "1", "1"), str(i)) for i in range(306)]
        bindings.append((foreign, "outside"))
        audit = checks["audit_sections"](
            sections, [ref for ref, item in bindings], declared_total=2)
        self.assertEqual(audit["cross_volume"], {foreign})
        count = checks["audit_identifiers"]
        by_source = count([(ref[0], item) for ref, item in bindings])
        by_owner = count([(ref[1], item) for ref, item in bindings])
        self.assertEqual(by_source["by_volume"], {5: 307})
        self.assertEqual(by_owner["by_volume"], {5: 306, 3: 1})

    def test_duplicate_catalog_key_is_ambiguous(self):
        section = (3, "15", "2", True)
        with self.assertRaises(ValueError):
            checks["audit_sections"]([section, section], [], declared_total=1)
