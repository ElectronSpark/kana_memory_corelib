"""Exercise the renderer with synthetic paths, without original source charts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import runpy
import unittest
import xml.etree.ElementTree as ET

tool = runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/build_origin_diagrams.py"))
NS = "{" + tool["NS"] + "}"


class DiagramTest(unittest.TestCase):
    def setUp(self):
        chart = ET.Element(NS + "svg")
        ET.SubElement(chart, NS + "path", d="M0 0L1 1", fill="#ff0000")
        ET.SubElement(chart, NS + "path", d="M1 1L0 0", fill="#000")
        self.charts = {"example":("example.svg", chart)}
        self.layout = dict(script="hiragana", source_ids=["example"],
                           parts={part:dict(rect=[0,0,2,2], path_indices_zero_based=[0,1])
                                  for part in ("regular","modern","cursive")})

    def render(self, ref=False):
        return ET.fromstring(tool["compose"](self.layout, self.charts, teaching_reference=ref))

    def test_unverified_stage_kept_separate(self):
        main = self.render()
        ref = self.render(True)
        self.assertEqual(main.get("width"), "640")
        self.assertEqual(ref.get("width"), "960")
        self.assertEqual(len(main.findall(NS+"svg")), 2)
        self.assertEqual(len(ref.findall(NS+"svg")), 3)
        self.assertEqual(len(main.findall(NS+"path")), 0)
        self.assertEqual(len(ref.findall(NS+"path")), 0)

    def test_katakana_highlight_and_arrows(self):
        self.layout["script"] = "katakana"
        svg = self.render()
        self.assertEqual(len(svg.findall(NS+"path")), 2)
        middle = svg.findall(NS+"svg")[1]
        self.assertEqual([p.get("fill") for p in middle.iter(NS+"path")],
                         [tool["ACCENT"],tool["FAINT"]])
        with self.assertRaises(ValueError):
            self.render(True)

    def test_original_sha_required_before_parse(self):
        with TemporaryDirectory() as d:
            path = Path(d)/"example.svg"
            original = ET.tostring(self.charts["example"][1])
            path.write_bytes(original)
            reg = {"example":dict(source_file=path.name, sha256=hashlib.sha256(original).hexdigest())}
            self.assertIn("example", tool["load_charts"](Path(d), reg))
            path.write_bytes(b"not the original")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                tool["load_charts"](Path(d), reg)


class OriginAuditTest(unittest.TestCase):
    def setUp(self):
        self.registry = {}
        self.originals = {}
        self.pngs = {}
        self.cards = []
        records = []
        for source in tool["SOURCES"]:
            name = source + ".svg"
            data = f'<svg id="{source}"/>'.encode()
            self.originals[name] = data
            self.registry[source] = dict(
                source_file=name, sha256=hashlib.sha256(data).hexdigest(),
                license="CC-BY-SA-3.0" if source.endswith("classic") else "CC0-1.0")
        for script in ("hiragana", "katakana"):
            for i in range(48):
                key = str(3064 + i)
                name = f"{script}-{key}.png"
                source = ("glyph-katakana-classic" if name == "katakana-3064.png"
                          else f"glyph-{script}-cc0")
                fields = dict(script=script, kana_id=key, han_character="X")
                layout = dict(fields, source_ids=[source], parts=dict(regular={}, modern={}))
                record = dict(fields, source_ids=[source], source_layout_record=layout, image=name,
                              license=self.registry[source]["license"], width=960, height=280,
                              sha256=self.add_png(name))
                if script == "hiragana":
                    layout["parts"]["cursive"] = {}
                    ref = "ref-" + name
                    record.update(width=640, reference_image=ref, reference_width=960,
                                  reference_height=280, reference_sha256=self.add_png(ref),
                                  intermediate_status="unverified_modern_illustration",
                                  review=dict(kana_id=key, source_ids=[source]))
                records.append(record)
                self.cards.append(("card-" + name, "lesson-" + name, script, key, name))
        self.doc = dict(schema_version=1, record_count=len(records), records=records)

    def add_png(self, name):
        self.pngs[name] = name.encode()
        return hashlib.sha256(self.pngs[name]).hexdigest()

    def audit(self):
        return tool["audit_origins"](self.doc, self.registry, cards=self.cards,
                                     originals=self.originals, pngs=self.pngs)

    def test_missing_originals_keep_impact_visible(self):
        self.originals.clear()
        report = self.audit()
        self.assertEqual(report["scripts"], {"hiragana": 48, "katakana": 48})
        self.assertEqual(report["licenses"], {"CC0-1.0": 95, "CC-BY-SA-3.0": 1})
        self.assertEqual(len(report["images"]), 144)
        self.assertEqual(report["card_count"], 96)
        self.assertCountEqual(report["issues"], ["missing: " + k + ".svg" for k in self.registry])
        for key in self.registry:
            self.assertEqual(report["sources"][key]["status"], "missing")
        special = report["sources"]["glyph-katakana-classic"]
        self.assertEqual(special["images"], ["katakana-3064.png"])
        self.assertEqual(special["lessons"], ["lesson-katakana-3064.png"])
        self.assertEqual(special["cards"], ["card-katakana-3064.png"])

    def test_reference_only_part_does_not_affect_primary(self):
        record = self.doc["records"][0]
        layout = record["source_layout_record"]
        extra = "glyph-katakana-cc0"
        record["source_ids"].append(extra)
        layout["source_ids"].append(extra)
        layout["parts"]["cursive"]["source_id"] = extra
        report = self.audit()
        self.assertEqual(report["issues"], [])
        images = report["sources"][extra]["images"]
        self.assertIn("ref-hiragana-3064.png", images)
        self.assertNotIn("hiragana-3064.png", images)
        self.assertNotIn("lesson-hiragana-3064.png", report["sources"][extra]["lessons"])

    def test_same_totals_wrong_exception(self):
        first, second = self.doc["records"][48:50]
        first["image"], second["image"] = second["image"], first["image"]
        first["sha256"], second["sha256"] = second["sha256"], first["sha256"]
        for index in (48, 49):
            self.cards[index] = (*self.cards[index][:4], self.doc["records"][index]["image"])
        self.assertIn("unexpected attribution", self.audit()["issues"])

    def test_card_checked_independently_of_hashes(self):
        card = self.cards.pop()
        self.assertIn("unlinked: " + card[-1], self.audit()["issues"])
        self.cards.append((*card[:3], "wrong", card[-1]))
        with self.assertRaises(ValueError):
            self.audit()

    def test_undeclared_part_source(self):
        layout = self.doc["records"][48]["source_layout_record"]
        layout["parts"]["regular"]["source_id"] = "glyph-katakana-cc0"
        with self.assertRaises(ValueError):
            self.audit()

    def test_reused_card_keeps_both_lessons(self):
        card, lesson, script, kana, name = self.cards[48]
        self.cards.append((card, "another", script, kana, name))
        report = self.audit()
        self.assertEqual(report["card_count"], 96)
        self.assertEqual(report["images"][name]["cards"], [card])
        self.assertCountEqual(report["images"][name]["lessons"], [lesson, "another"])
        self.assertCountEqual([row for row in report["links"] if row["card"] == card],
                              [dict(card=card, lesson=value, image=name)
                               for value in (lesson, "another")])
        self.cards.append(self.cards[-1])
        with self.assertRaises(ValueError):
            self.audit()

    def test_png_and_original_checked_separately(self):
        source = "glyph-katakana-classic"
        self.originals[source + ".svg"] = b"changed"
        del self.pngs["ref-hiragana-3064.png"]
        self.pngs["extra.png"] = b"extra"
        report = self.audit()
        self.assertEqual(report["images"]["katakana-3064.png"]["status"], "hash_match")
        self.assertCountEqual(report["issues"], ["mismatch: glyph-katakana-classic.svg",
                                                 "missing: ref-hiragana-3064.png",
                                                 "unexpected PNG: extra.png"])


if __name__ == "__main__":
    unittest.main()
