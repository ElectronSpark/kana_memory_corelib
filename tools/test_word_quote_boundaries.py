"""Check selected inline readings, word boundaries and intentionally partial glosses."""
import json
import unittest

from check_word_revisions import TREE, checksum
from content_source_split import parse_manifest, read_index


class QuoteBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lessons = {}
        cls.readings = {}
        for root, dest in [(TREE / 'structured_lessons_words', cls.lessons),
                           (TREE.parent / 'side_files/card_quote_readings', cls.readings)]:
            manifest = parse_manifest((root / 'manifest.json').read_bytes())
            if root.parent == TREE:
                header, = [e for e in read_index(TREE) if e['dir'] == root.name]
                if not manifest['document'].items() <= header.items():
                    raise AssertionError(root.name)
            for row in manifest['parts']:
                tokens = row.get('key', '').split(':')
                if len(tokens) < 4 or tokens[3] not in {
                    'おつかれさま', 'きゅうじつ', 'げんざい', 'こくりつ', 'ぜんたい',
                    'だいひょう', 'にっちゅう', 'ねんまつ', 'ぼう', 'はんとし'
                }:
                    continue
                raw = (root / row['file']).read_bytes()
                if checksum(raw) != row['sha256'] or len(raw) != row['bytes']:
                    raise AssertionError(row['file'])
                dest[tokens[3]] = json.loads(raw)

    def test_polite_ending_is_not_a_reading(self):
        text = self.lessons['おつかれさま']['blocks'][1]['items'][1]
        readings = self.readings['おつかれさま']['blocks.1.items.1']
        self.assertNotIn('（でした）', text)
        self.assertEqual(set(readings), {'ご苦労様', 'ご苦労様でした'})
        for quote, spans in readings.items():
            self.assertEqual(text.count('「' + quote + '」'), 1)
            self.assertEqual(quote[1:3], '苦労')
            self.assertEqual(spans, [[1, 3, 'くろう', 'analyser', None]])

    def test_partial_annotations_survive(self):
        birthday = self.readings['きゅうじつ']['blocks.2.items.1']['誕生日（び）']
        self.assertEqual(birthday[0][:3], [0, 2, 'たんじょう'])
        phrase = '日本全体（にほんぜんたい）・部屋全体（へやぜんたい）'
        self.assertEqual(self.readings['ぜんたい']['blocks.1.items.0'][phrase],
                         [[14, 16, 'へや', 'course', ['部屋', 'へや']]])

    def test_full_readings(self):
        for word, path, quote in [
            ('げんざい', 'blocks.1.items.0', '三月一日現在（さんがつついたちげんざい）'),
            ('こくりつ', 'blocks.1.items.0', '国立市（くにたちし）'),
            ('だいひょう', 'blocks.1.items.0', '日本代表（にほんだいひょう）'),
            ('ねんまつ', 'blocks.0.text', '大掃除（おおそうじ）'),
            ('ぼう', 'blocks.1.rows.1.1', '素晴（すば）らしい'),
            ('はんとし', 'blocks.1.items.0', '半年間（はんとしかん）'),
        ]:
            with self.subTest(word=word):
                text = self.lessons[word]
                for part in path.split('.'):
                    text = text[int(part)] if isinstance(text, list) else text[part]
                self.assertIn(quote, text)
                self.assertNotIn(path, self.readings[word])

    def test_nicchu(self):
        lesson = self.lessons['にっちゅう']
        self.assertNotIn('にちじゅう', str(lesson))
        self.assertIn('日中友好（にっちゅうゆうこう）', lesson['blocks'][1]['rows'][1][1])
        self.assertIn('日中（にっちゅう）', lesson['blocks'][1]['rows'][1][0])
        self.assertEqual(lesson['blocks'][0]['text'].count('日中（にっちゅう）'), 2)
        readings = self.readings['にっちゅう']
        self.assertFalse(any(k.startswith('blocks.') for k in readings))
        notes = readings['notes.0.0']
        word = [0, 2, 'にっちゅう', 'course', ['日中', 'にっちゅう']]
        self.assertEqual(notes['日中の気温'], [word, [3, 5, 'きおん', 'analyser', None]])
        self.assertEqual(notes['日中は留守にする'], [word, [3, 5, 'るす', 'course', ['留守', 'るす']]])


if __name__ == '__main__':
    unittest.main()
