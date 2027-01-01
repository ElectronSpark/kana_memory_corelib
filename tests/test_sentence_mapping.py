"""Synthetic, edition-scoped lexical sentence comparisons."""
from pathlib import Path
import runpy
import unittest

module = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_sentence_mapping.py"
))
audit_mapping = module["audit_mapping"]
clean_mapping = module["clean_mapping"]
VERSIONS = dict(source_version="v2", reviewed_version="v2", active_version="v2")


class SentenceMappingTest(unittest.TestCase):
    def test_same_triples_with_changed_source_or_links(self):
        reviewed = [(1, 10, 1), (2, 10, 1), (1, 20, 1), (1, 30, 1)]
        active = reviewed + [(3, 10, 1)]
        result = audit_mapping(
            active, reviewed, active, **VERSIONS,
            reviewed_fingerprints={10: "links-2", 20: "source-a", 30: "stable"},
            active_fingerprints={10: "links-3", 20: "source-b", 30: "stable"},
        )
        self.assertEqual(result["stale_sentences"], {10, 20})
        self.assertEqual(result["aligned"], {(1, 30, 1)})
        self.assertEqual(result["unexpected"], {(3, 10, 1)})
        self.assertFalse(result["missing"])

    def test_missing_fingerprints_cannot_confirm_a_match(self):
        rows = [(1, 10, 1), (1, 20, 1), (1, 30, 1)]
        result = audit_mapping(rows, rows, rows, **VERSIONS)
        self.assertEqual(result["stale_sentences"], {10, 20, 30})
        self.assertFalse(result["aligned"])
        result = audit_mapping(
            rows, rows, rows, **VERSIONS,
            reviewed_fingerprints={10: "a"}, active_fingerprints={20: "b"},
        )
        self.assertEqual(result["stale_sentences"], {10, 20, 30})
        self.assertFalse(result["aligned"])
        for options in (dict(reviewed_fingerprints={}), dict(active_fingerprints={}),
                        dict(reviewed_fingerprints={10: " "}, active_fingerprints={})):
            with self.subTest(options=options), self.assertRaises(ValueError):
                audit_mapping(rows, rows, rows, **VERSIONS, **options)

    def test_count_distinct_stale_and_unreviewed_pairs(self):
        stale = [(i % 35, i % 26, 1) for i in range(57)]
        unreviewed = [(i, i, 1) for i in range(100, 180)]
        active = stale + unreviewed
        result = audit_mapping(
            active, stale, active, **VERSIONS,
            reviewed_fingerprints=dict.fromkeys(range(26), "before"),
            active_fingerprints=dict.fromkeys(range(26), "after"),
        )
        self.assertEqual(result["stale_sentences"], set(range(26)))
        self.assertEqual(result["unexpected"], set(unreviewed))
        self.assertFalse(result["aligned"])

    def test_cleanup_filters_repeated_links_and_preserves_supported_resources(self):
        stale = [(i % 35, i % 26, 1) for i in range(57)]
        unreviewed = [(i, i, 1) for i in range(100, 180)]
        good = [(200, 300, 1), (201, 300, 2)]
        active = stale + unreviewed + good
        retired = [row[:2] for row in stale + unreviewed]

        def references(rows, count):
            result = {i: [] for i in range(rows)}
            for i in range(count):
                result[i % rows].append(retired[i % len(retired)])
            return result

        entries = references(136, 214)
        kana = references(648, 1009)
        keep = [(201, 300), (200, 300), (201, 300)]
        entries[0] = keep[:1] + entries[0] + keep[1:]
        kana[1].append(keep[1])
        annotations = {s: str(s) for s in range(26)}
        translations = {s: str(s) for s in range(18)}
        result = clean_mapping(
            active, stale + good, active, **VERSIONS,
            reviewed_fingerprints={**dict.fromkeys(range(26), "old"), 300: "ok"},
            active_fingerprints={s: "ok" for _, s, _ in active},
            embedded_entries=entries, kana=kana,
            annotations={**annotations, 300: "valid", 100: "unsupported"},
            natural_translations=translations, order_translations=translations,
            support={"annotations": {0}, "natural_translations": {1},
                     "order_translations": {2}},
        )
        self.assertEqual(result["active"], set(good))
        removed = {(e, s) for e, s, _ in set(active) - result["active"]}
        self.assertEqual(len(removed), 137)
        self.assertTrue(set(retired[:24]) <= removed)
        self.assertEqual(result["embedded_entries"],
                         {i: keep if i == 0 else [] for i in range(136)})
        self.assertEqual(result["kana"],
                         {i: [keep[1]] if i == 1 else [] for i in range(648)})
        self.assertEqual(result["reverse_index"], {300: {(200, 1), (201, 2)}})
        self.assertEqual(result["active_fingerprints"], {300: "ok"})
        self.assertEqual(result["annotations"], {0: "0", 300: "valid"})
        self.assertEqual(result["natural_translations"], {1: "1"})
        self.assertEqual(result["order_translations"], {2: "2"})
        self.assertEqual(sum(map(len, entries.values())), 214 + len(keep))
        self.assertEqual(sum(map(len, kana.values())), 1010)

    def test_missing_link_preserves_shared_sentence_across_cleanups(self):
        reviewed = [(1, 10, 1), (2, 10, 1)]
        snapshot = dict(active=[[1, 10, 1]], active_fingerprints={10: "ok"},
                        embedded_entries={1: [(1, 10)]}, kana={2: [(1, 10)]})
        for _ in range(2):
            snapshot = clean_mapping(
                reviewed, reviewed, iter(snapshot["active"]), **VERSIONS,
                reviewed_fingerprints={10: "ok"},
                active_fingerprints=snapshot["active_fingerprints"],
                embedded_entries=snapshot["embedded_entries"], kana=snapshot["kana"],
                annotations={}, natural_translations={}, order_translations={}, support={},
            )
            self.assertEqual(snapshot["active"], {(1, 10, 1)})
            self.assertEqual(snapshot["active_fingerprints"], {10: "ok"})
            self.assertEqual(snapshot["embedded_entries"], {1: [(1, 10)]})
            self.assertEqual(snapshot["kana"], {2: [(1, 10)]})
            self.assertEqual(snapshot["reverse_index"], {10: {(1, 1)}})

    def test_shared_sentence_loses_fingerprint_when_a_link_is_removed(self):
        active = [(1, 10, 1), (2, 10, 1)]
        refs = {1: [(1, 10), (2, 10)]}
        result = clean_mapping(
            active, active[:1], iter(active), **VERSIONS,
            reviewed_fingerprints={10: "original"}, active_fingerprints={10: "original"},
            embedded_entries=refs, kana=refs, annotations={10: "shared"},
            natural_translations={}, order_translations={}, support={},
        )
        self.assertEqual(result["active"], {active[0]})
        self.assertEqual(result["embedded_entries"], {1: [(1, 10)]})
        self.assertEqual(result["kana"], {1: [(1, 10)]})
        self.assertEqual(result["reverse_index"], {10: {(1, 1)}})
        self.assertFalse(result["active_fingerprints"])
        self.assertEqual(result["annotations"], {10: "shared"})

    def test_equal_counts_hide_swapped_senses(self):
        source = [(1, 10, None), (1, 20, 1), (2, 10, None)]
        reviewed = [(1, 10, 1), (1, 20, 2)]
        active = [(1, 10, 2), (1, 20, 1), (2, 10, 1)]
        result = audit_mapping(source, reviewed, active[:2], **VERSIONS)
        self.assertEqual(result["missing"], set(reviewed))
        self.assertEqual(result["unexpected"], set(active[:2]))
        self.assertEqual(result["changed_pairs"], {(1, 20)})
        self.assertEqual(result["unresolved"], {(2, 10)})
        self.assertFalse(result["aligned"])

        fingerprints = {10: "a", 20: "b"}
        result = audit_mapping(source, reviewed, reviewed + active[2:], **VERSIONS,
                               reviewed_fingerprints=fingerprints,
                               active_fingerprints=fingerprints)
        self.assertEqual(result["unexpected"], {(2, 10, 1)})
        self.assertEqual(result["aligned"], set(reviewed))

    def test_partial_dual_is_not_a_complete_match(self):
        source = [(1, 10, 2)]
        reviewed = [(1, 10, 3), (1, 10, 2)]
        result = audit_mapping(source, reviewed, reviewed[1:], **VERSIONS)
        self.assertEqual(result["missing"], {(1, 10, 3)})
        self.assertFalse(result["changed_pairs"])
        self.assertFalse(result["aligned"])

    def test_reject_mixed_versions_and_duplicate_active_rows(self):
        rows = [(1, 10, 1)]
        for key in VERSIONS:
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit_mapping(rows, rows, rows, **{**VERSIONS, key: "v1"})
        with self.assertRaises(ValueError):
            audit_mapping(rows, rows, rows * 2, **VERSIONS)

    def test_shared_pairs_and_pending_source_translations(self):
        # Synthetic IDs only. Extra entries share a sentence, extra senses share a pair.
        excluded = [(1, s, 1) for s in range(677)]
        excluded += [(2, s, 1) for s in range(19)]
        excluded += [(2, s, 1) for s in range(608, 611)]
        retained = [(3, s, 1) for s in range(608, 677)]
        retained += [(4, s, 1) for s in [608, 609, *range(619, 626), 660]]
        source = excluded + retained + [(3, 677, 1)]
        reviewed = retained + [(3, 677, 1), (3, 660, 2)]
        fingerprints = dict.fromkeys(range(608, 678), "same")
        result = audit_mapping(
            source, reviewed, reviewed + excluded[:1] + excluded[-1:], **VERSIONS,
            reviewed_fingerprints=fingerprints, active_fingerprints=fingerprints,
            pending_translation_sentences=iter([0, *range(660, 678)]),
        )
        self.assertEqual(len(result["unresolved"]), 699)
        self.assertEqual(result["unresolved_only_sentences"], set(range(608)))
        self.assertEqual(result["shared_sentences"], set(range(608, 677)))
        self.assertEqual(result["shared_unresolved_pairs"],
                         {(e, s) for e, s, _ in excluded if s >= 608})
        self.assertEqual(len(result["shared_unresolved_pairs"]), 72)
        pairs = result["shared_aligned_pairs"]
        self.assertEqual(pairs, {(e, s) for e, s, _ in retained})
        self.assertEqual(len(pairs), 79)
        pending = result["pending_translation_sentences"]
        self.assertEqual(pending, set(range(660, 677)))
        self.assertEqual(sum(s in pending for _, s in pairs), 18)
        self.assertEqual(sum(619 <= s < 660 for _, s in pairs), 48)
        self.assertEqual(result["aligned"], set(reviewed))

    def test_pending_translation_cannot_qualify_a_stale_pair(self):
        source = [(1, 10, 1), (2, 10, None)]
        result = audit_mapping(
            source, source[:1], source[:1], **VERSIONS,
            reviewed_fingerprints={10: "old"}, active_fingerprints={10: "new"},
            pending_translation_sentences=[10],
        )
        self.assertEqual(result["stale_sentences"], {10})
        self.assertFalse(result["shared_sentences"])
        self.assertFalse(result["pending_translation_sentences"])
        with self.assertRaises(ValueError):
            audit_mapping(source, [], [], **VERSIONS, pending_translation_sentences=[True])

    def test_synthetic_population(self):
        # Synthetic partition only. The real distribution needs separate review.
        source = [(1, i, None if i <= 9112 else 1) for i in range(1, 11656)]
        changed = {(1, i) for i in range(9113, 9201)}
        dual = {(1, i) for i in range(1, 5)}
        unresolved = {(1, i) for i in range(5, 841)}
        reviewed = [(e, s, 2 if (e, s) in changed or sense is None else 1)
                    for e, s, sense in source if (e, s) not in unresolved]
        reviewed.extend((e, s, 3) for e, s in dual)
        fingerprints = {s: str(s) for _, s, _ in reviewed}
        result = audit_mapping(source, reviewed, reversed(reviewed), **VERSIONS,
                               reviewed_fingerprints=fingerprints,
                               active_fingerprints=fingerprints)
        self.assertEqual(len(result["unaligned"]), 9112)
        self.assertEqual(len(result["specified"]), 2543)
        self.assertEqual(result["changed_pairs"], changed)
        self.assertEqual(result["dual"], dual)
        self.assertEqual(result["unresolved"], unresolved)
        self.assertEqual(len({(e, s) for e, s, _ in result["aligned"]}), 10819)
        self.assertEqual(len(result["aligned"]), 10823)
        self.assertFalse(result["missing"])
        self.assertFalse(result["unexpected"])
