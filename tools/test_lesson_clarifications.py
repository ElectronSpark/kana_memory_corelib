"""Targeted checks for two word cards and a single answer explanation."""
import json
import re
import unittest

from check_word_revisions import TREE, checksum, fingerprint
from content_source_split import parse_manifest, read_index


class WordClarifications(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ids = {
            'specific': 'word:jmdict:1245050:ぐたいてき:jmdict:1245050:sense:1',
            'patient': 'word:jmdict:1212210:かんじゃ:jmdict:1212210:sense:1',
        }
        index = {r['dir']: r for r in read_index(TREE)}
        cls.rows = {}
        for ns, folder in [('structured_lessons_words', 'LESSONS'), ('varied_practice', 'items'),
                           ('card_quote_readings', '@items')]:
            root = (TREE.parent / 'side_files' if folder == '@items' else TREE) / ns
            manifest = parse_manifest((root / 'manifest.json').read_bytes())
            if folder != '@items':
                for k in ('sha256', 'bytes'):
                    if index[ns][k] != manifest['document'][k]:
                        raise AssertionError((ns, k))
            for label, cid in ids.items():
                if ns == 'varied_practice' and label != 'patient':
                    continue
                part, = [p for p in manifest['parts'] if p.get('key') == cid
                         and p['file'].startswith(folder + '/')]
                raw = (root / part['file']).read_bytes()
                if checksum(raw) != part['sha256'] or len(raw) != part['bytes']:
                    raise AssertionError(part['file'])
                cls.rows[ns, label] = json.loads(raw)

    def test_specific_quotes_by_field(self):
        lesson = self.rows['structured_lessons_words', 'specific']
        readings = self.rows['card_quote_readings', 'specific']
        rows = lesson['blocks'][1]['rows']
        self.assertNotIn('「的」', rows[1][1])
        self.assertIn('具体的な話', rows[1][1])
        self.assertEqual(set(lesson), {'focus', 'blocks'})
        fields = {'focus': lesson['focus'], 'blocks.1.rows.0.1': rows[0][1],
                  'blocks.1.rows.1.1': rows[1][1]}
        words = {'具体的': 'ぐたいてき', '例': 'れい', '説明': 'せつめい', '話': 'はなし'}
        for field, text in fields.items():
            quotes = re.findall('「([^」]+)」', text)
            self.assertEqual(set(readings[field]), {s for s in quotes if re.search('[一-鿿]', s)})
            for s, spans in readings[field].items():
                expected = [[m.start(), m.end(), words[m[0]], 'course', [m[0], words[m[0]]]]
                            for m in re.finditer('[一-鿿]+', s)]
                self.assertEqual(spans, expected)

    def test_patient_inline_readings(self):
        lesson = self.rows['structured_lessons_words', 'patient']
        readings = self.rows['card_quote_readings', 'patient']
        for field, text in [('focus', lesson['focus']),
                            ('blocks.1.items.0', lesson['blocks'][1]['items'][0])]:
            self.assertNotIn(field, readings)
            self.assertNotIn('唯独', text)
            self.assertIn('患者（かんじゃ）', text)
            for quote in re.findall('「([^」]+)」', text):
                if re.search('[一-鿿]', quote):
                    self.assertRegex(quote, r'^[一-鿿]+（[ぁ-ん]+）(?:さん)?$')

    def test_patient_explanation(self):
        item = self.rows['varied_practice', 'patient']
        q = item['templates']['vocab_meaning'][0]
        key = fingerprint(q)
        self.assertEqual(key, 'c4b0d25265ac158247fa8b272081e25355bfeec2e0cd667a94004db6561d3847')
        self.assertEqual(q['answer'], '患者')
        notes = item['contexts'][key]['option_notes']
        self.assertEqual(set(q['choices']), set(notes))
        note = notes['感谢；谢意']
        self.assertIn('感謝（かんしゃ）', note)
        self.assertIn('かんじゃ', note)
        self.assertNotIn('连浊', note)


if __name__ == '__main__':
    unittest.main()
