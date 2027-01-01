"""Synthetic checks for sense-specific entry readings."""
from pathlib import Path
import runpy
import unittest
import xml.etree.ElementTree as ET


entry_readings = runpy.run_path(str(
    Path(__file__).resolve().parents[1] / "tools/check_entry_readings.py"
))["entry_readings"]


class EntryReadingsTest(unittest.TestCase):
    def test_restrictions_intersect_in_source_order(self):
        entry = ET.fromstring("""
            <entry>
              <ent_seq>1</ent_seq>
              <k_ele><keb>乙</keb></k_ele>
              <k_ele><keb>甲</keb></k_ele>
              <r_ele><reb>う</reb><re_restr>甲</re_restr></r_ele>
              <r_ele><reb>い</reb></r_ele>
              <r_ele><reb>あ</reb><re_restr>乙</re_restr></r_ele>
              <r_ele><reb>え</reb><re_nokanji/></r_ele>
              <sense><pos>n</pos><gloss>all</gloss></sense>
              <sense><stagk>乙</stagk><stagr>う</stagr><stagr>あ</stagr>
                <xref>X</xref><gloss>limited</gloss></sense>
            </entry>
        """)
        before = ET.tostring(entry)
        common = dict(sources=(), sense=1, pos=("n",), xrefs=(), glosses=("all",))
        self.assertEqual(entry_readings(entry), [
            dict(common, form="乙", main="い", others=("あ",)),
            dict(common, form="甲", main="う", others=("い",)),
            dict(common, form=None, main="え", others=()),
            dict(sources=(), sense=2, form="乙", main="あ", others=(), pos=("n",),
                 xrefs=("X",), glosses=("limited",)),
        ])
        self.assertEqual(ET.tostring(entry), before)

    def test_sources_do_not_follow_inherited_pos(self):
        entry = ET.fromstring("""
            <entry>
              <ent_seq>3</ent_seq>
              <r_ele><reb>a</reb></r_ele>
              <sense><pos>n</pos><lsource xml:lang="fra" ls_type="part">A</lsource>
                <lsource ls_wasei="y"/><gloss>first</gloss></sense>
              <sense><gloss>second</gloss></sense>
            </entry>
        """)
        first, second = entry_readings(entry)
        self.assertEqual(first["sources"], (("A", "fra", "part", False),
                                            ("", "eng", "full", True)))
        self.assertEqual(second["pos"], ("n",))
        self.assertEqual(second["sources"], ())

    def test_kana_only_sense_numbers_and_pos(self):
        entry = ET.fromstring("""
            <entry>
              <ent_seq>2</ent_seq>
              <r_ele><reb>か</reb></r_ele>
              <r_ele><reb>あ</reb></r_ele>
              <sense><pos>n</pos><gloss>first</gloss></sense>
              <sense><xref>Y</xref></sense>
              <sense><stagr>あ</stagr><pos>adv</pos><gloss>third</gloss></sense>
              <sense><gloss>fourth</gloss></sense>
            </entry>
        """)
        common = dict(sources=(), form=None, main="か", others=("あ",), xrefs=())
        self.assertEqual(entry_readings(entry), [
            dict(common, sense=1, pos=("n",), glosses=("first",)),
            dict(common, sense=2, pos=("n",), xrefs=("Y",), glosses=()),
            dict(common, sense=3, main="あ", others=(), pos=("adv",), glosses=("third",)),
            dict(common, sense=4, pos=("adv",), glosses=("fourth",)),
        ])


if __name__ == "__main__":
    unittest.main()
