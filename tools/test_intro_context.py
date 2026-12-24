"""Pinned checks for six early, clickable usage questions."""
import json
import re
import unittest
from check_word_revisions import TREE, fingerprint
from content_source_split import parse_manifest, read_index

NAMES = {'バス': '駅で（　）に乗ります。', 'コーヒー': '朝、（　）を飲みます。',
         'カメラ': 'これは父の（　）です。', 'メニュー': 'すみません、（　）をください。',
         'テーブル': 'この部屋には（　）があります。', 'ホテル': 'これは（　）の部屋の鍵です。'}


class IntroContext(unittest.TestCase):
    def test_bound_context(self):
        from hashlib import sha256
        index = {q['dir']: q for q in read_index(TREE)}
        manifests = {}
        for ns in ('context_choice', 'question_dependencies', 'question_readings'):
            m = parse_manifest((TREE / ns / 'manifest.json').read_bytes())
            self.assertEqual(m['document']['sha256'], index[ns]['sha256'])
            manifests[ns] = {q['key']: q for q in m['parts'] if q.get('file', '').startswith('items/')}
        for word, prompt in NAMES.items():
            with self.subTest(word=word):
                cid, = [k for k in manifests['context_choice'] if ':' + word + ':' in k]
                sides = []
                for ns, table in manifests.items():
                    raw = (TREE / ns / table[cid]['file']).read_bytes()
                    self.assertEqual(sha256(raw).hexdigest(), table[cid]['sha256'])
                    sides.append(json.loads(raw))
                item, deps, reads = sides
                kind = 'vocab_context_choice'
                q, = [v for v in item['templates'][kind] if v['prompt'] == prompt]
                key = fingerprint(q)
                self.assertIn(key, item['contexts'])
                self.assertEqual(q['input_mode'], 'choice')
                self.assertEqual(q['answer'], word)
                self.assertEqual(q['choices'].count(word), 1)
                self.assertEqual(set(q['option_notes']), set(q['choices']))
                self.assertEqual(len(set(q['choices'])), 4)
                self.assertIn(prompt.replace('（　）', word), q['feedback'])
                self.assertNotIn(word, prompt + q['task'])
                practice = q['practice']
                self.assertEqual(practice['assessed_ids'], [cid])
                self.assertEqual(practice.get('opens_after_reviews', 0), 0)
                dep = deps[kind][key]
                self.assertEqual(set(dep['grammar'] + dep['words']), set(practice['background_ids']))
                self.assertNotIn(cid, practice['background_ids'])
                self.assertFalse(dep.get('oov'))
                reading = reads[kind][key]
                options = reading.get('options', {})
                others = set(q['choices']) - {word}
                self.assertEqual(set(options), {s for s in others if re.search('[一-鿿]', s)})
                self.assertTrue(any(re.fullmatch('[ァ-ヺー]+', s) and s not in options for s in others))
                self.assertGreaterEqual(max(map(len, others)), len(word))
                self.assertEqual(set(reading['ids']), set(dep['words']))
                if word == 'バス':
                    self.assertEqual(others, {'カバン', '傘', '鍵'})
                for label in others - set(options):
                    kana = 'かばん' if label == 'カバン' else label
                    self.assertTrue(any(':' + kana + ':' in k for k in dep['words']), label)
                for option, spans in options.items():
                    (start, end, kana, idx), = spans
                    self.assertEqual(option[start:end], option)
                    self.assertIn(':' + kana + ':', reading['ids'][idx])
                spans = reading.get('fields', {}).get('prompt', [])
                for _, _, kana, idx in spans:
                    self.assertTrue(reading['ids'][idx].split(':')[3].startswith(kana))
                covered = {i for start, end, _, _ in spans for i in range(start, end)}
                self.assertEqual(covered, {i for i, c in enumerate(prompt) if '一' <= c <= '鿿'})


if __name__ == '__main__':
    unittest.main()
