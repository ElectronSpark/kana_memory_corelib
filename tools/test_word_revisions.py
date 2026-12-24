"""Small regression set for contextual meaning questions, including restored answers."""
import copy
import unittest
from check_word_revisions import TREE, check, check_pair, load_selected, fingerprint

TARGETS = (
    ('1245050', 'ぐたいてき'), ('1203650', 'がいこくじん'), ('1412170', 'だいひょう'),
    ('1212210', 'かんじゃ'), ('1237160', 'きょうじゅ'), ('1252390', 'けいさつ'),
    ('1420970', 'ちきゅう'), ('1306200', 'しよう'), ('1406150', 'そんざい'),
    ('1159810', 'いがく'), ('1192700', 'かがく'),
)
IDS = tuple(f'word:jmdict:{n}:{y}:jmdict:{n}:sense:1' for n, y in TARGETS)


class TestRevisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_selected(TREE, set(IDS))

    def test_history_and_current(self):
        report = check(set(IDS))
        self.assertEqual(len(report), 13)
        self.assertEqual({r['course_id'] for r in report if r['old'] == 2}, set(IDS))
        self.assertEqual({r['course_id'] for r in report if r['old'] < 2}, {IDS[0]})
        for row in report:
            self.assertGreater(row['new'], 2)
            item = self.data['varied_practice', 'items', row['course_id']]
            word = item['templates']['vocab_meaning'][row['old']]['answer']
            if row['old'] == 2:
                self.assertNotEqual(word, row['answer'])
            else:
                self.assertEqual(word, row['answer'])

    def test_usage_cues_keep_old_drafts(self):
        kind = 'vocab_usage'
        replaced = 0
        for cid in IDS[1:]:
            with self.subTest(course=cid):
                item = self.data['varied_practice', 'items', cid]
                retired = self.data['varied_practice', 'template_retirements', cid][item['item_fingerprint']][kind]
                variants = item['templates'][kind]
                self.assertEqual(len(variants), 2 + len(retired))
                for i, old in enumerate(variants[:2]):
                    key = fingerprint(old)
                    if old['answer'] in {'警察', '使用'} and i == 1:
                        self.assertNotIn(key, retired)
                        self.assertNotIn(old['answer'], old['task'])
                        continue
                    self.assertIn(old['answer'], old['task'])
                    self.assertIn(key, retired)
                    new, = [q for q in variants[2:] if q['practice'] == old['practice']]
                    current = fingerprint(new)
                    self.assertNotIn(current, retired)
                    self.assertEqual(dict(old, task=new['task']), new)
                    self.assertFalse(any(label in new['task'] for label in new['choices']))
                    self.assertEqual(new['choices'].count(new['answer']), 1)
                    self.assertIn(new['prompt'].replace('（　）', new['answer']), new['feedback'])
                    for h in (key, current):
                        notes = item['contexts'][h]['option_notes']
                        self.assertEqual(set(notes), set(new['choices']))
                        self.assertTrue(all(notes.values()))
                    for name in ('question_dependencies', 'question_readings'):
                        bindings = self.data[name, 'items', cid][kind]
                        self.assertEqual(bindings[key], bindings[current])
                    if old['answer'] == '科学' and i == 1:
                        self.assertIn('主题', new['task'])
                        self.assertIn('地点', item['contexts'][current]['option_notes']['近所'])
                    replaced += 1
        self.assertEqual(replaced, 18)

    def test_contextual_meaning_choices(self):
        def question(course, number=3):
            item = self.data['varied_practice', 'items', IDS[course]]
            q = item['templates']['vocab_meaning'][number]
            notes = item['contexts'][fingerprint(q)]['option_notes']
            self.assertEqual(set(notes), set(q['choices']))
            self.assertEqual(len(set(notes.values())), 4)
            return q

        for i in (3, 4):
            q = question(0, i)
            self.assertEqual(q['answer'], '具体的')
            self.assertTrue(all(len(x) == 3 and x.endswith('的') for x in q['choices']))
        self.assertIn('「決める」', question(0, 4)['feedback'])
        self.assertNotIn('具体的な例', question(0, 4)['feedback'])
        for i in (2, 8, 9, 10):
            self.assertEqual(len(set(map(len, question(i)['choices']))), 1)
        self.assertTrue(all('本县' in x for x in question(2)['choices']))
        self.assertTrue(all('大学' in x for x in question(4)['choices']))
        self.assertNotIn('学生', question(4)['feedback'])
        self.assertIn('附近的警方', question(5)['feedback'])
        for i in (9, 10):
            self.assertTrue(all(x.startswith('研究') and x.endswith('的学科')
                                for x in question(i)['choices']))

    def test_bad_side_tables(self):
        cid, kind = IDS[0], 'vocab_meaning'
        item = self.data['varied_practice', 'items', cid]
        old, new = [item['templates'][kind][i] for i in (2, 5)]
        args = (item['contexts'], self.data['question_dependencies', 'items', cid][kind],
                self.data['question_readings', 'items', cid][kind])
        for index in range(3):
            bad = copy.deepcopy(args)
            if index == 0:
                bad[0][fingerprint(new)]['option_notes'].pop(new['answer'])
            else:
                bad[index][fingerprint(new)] = {}
            with self.assertRaises(ValueError):
                check_pair(old, new, *bad)


if __name__ == '__main__':
    unittest.main()
