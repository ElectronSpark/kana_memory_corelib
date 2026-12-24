"""Check the preserved grammar draft and isolated unscored alternatives."""
import json
import unittest
from check_word_revisions import TREE, checksum, fingerprint, load_selected, parse_manifest, read_index

COURSE = 'grammar:basis:ni_motozuite'
KIND = 'grammar_cloze'
OLD = 'c9ef4b5503de7b78da83ccd62c3fa6f5c177913a79aebf756856f1c90a98b1de'
TARGET = ['に基づく', 'にもとづく', 'に基づいた', 'にもとづいた']
OTHER = ['に従った', 'にしたがった', 'に沿った', 'にそった']


class BasisCredit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_selected(TREE, {COURSE})
        cls.item = cls.data['varied_practice', 'items', COURSE]
        cls.retired = cls.data['varied_practice', 'template_retirements', COURSE][cls.item['item_fingerprint']]
        cls.templates = cls.item['templates'][KIND]
        cls.legacy, = [q for q in cls.templates if fingerprint(q) == OLD]
        cls.current, = [q for q in cls.templates if fingerprint(q) not in cls.retired[KIND]
                        and q['practice']['context_id'] == cls.legacy['practice']['context_id']]

    def test_retired_and_active(self):
        self.assertEqual(self.retired[KIND].count(OLD), 1)
        self.assertEqual(self.legacy['accepted_answers'], TARGET + OTHER)
        self.assertEqual(self.current['accepted_answers'], TARGET)
        self.assertTrue(self.current['strict'])
        self.assertEqual(self.current['input_mode'], 'text')
        self.assertEqual(self.current['answer'], TARGET[0])
        self.assertEqual(self.current['prompt'], '規則（　）判断です。')
        for key in ('task', 'prompt', 'answer', 'practice'):
            self.assertEqual(self.legacy[key], self.current[key])
        for word in TARGET[::2] + OTHER[::2] + ['不计分']:
            self.assertIn(word, self.current['feedback'])
        for kind, templates in self.item['templates'].items():
            for q in templates:
                if fingerprint(q) not in self.retired.get(kind, []):
                    self.assertFalse(set(OTHER).intersection(q.get('accepted_answers', [])))

    def test_unscored_overlay(self):
        directory = TREE / 'answer_overlay'
        manifest = parse_manifest((directory / 'manifest.json').read_bytes())
        header, = [h for h in read_index(TREE) if h['dir'] == directory.name]
        self.assertEqual(header['sha256'], manifest['document']['sha256'])
        part, = [p for p in manifest['parts'] if p.get('key') == COURSE]
        raw = (directory / part['file']).read_bytes()
        self.assertEqual((len(raw), checksum(raw)), (part['bytes'], part['sha256']))
        overlay = json.loads(raw)
        self.assertNotIn(OLD, overlay[KIND])
        self.assertEqual(overlay[KIND][fingerprint(self.current)], {'accepted_unscored': OTHER})
        self.assertFalse(set(self.current['accepted_answers']).intersection(OTHER))

    def test_side_bindings(self):
        key = fingerprint(self.current)
        for side in ('question_dependencies', 'question_readings'):
            table = self.data[side, 'items', COURSE][KIND]
            self.assertEqual(table[OLD], table[key])
        self.assertEqual(self.item['contexts'][OLD], self.item['contexts'][key])
        reading = self.data['question_readings', 'items', COURSE][KIND][key]
        self.assertEqual([(self.current['prompt'][i:j], kana) for i, j, kana, _ in reading['fields']['prompt']],
                         [('規則', 'きそく'), ('判断', 'はんだん')])


if __name__ == '__main__':
    unittest.main()
