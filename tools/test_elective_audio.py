"""Check sound-only prompts without importing the engine or synthesising audio."""
import json
import unittest
from check_word_revisions import TREE, fingerprint, load_selected


class ElectiveAudio(unittest.TestCase):
    def test_first_listening(self):
        wanted = set(('ゲーム セット タオル シャツ スケジュール コンサート サッカー テニス サービス チョコレート '
                      'クリーニング ストレス インフルエンザ ターミナル ソファ クラス グループ キッチン スピーカー '
                      'データ テキスト ティッシュ キャッシュカード ガイド コース ステージ アイデア システム').split())
        chapters = {}
        for path in (TREE / 'vocabulary_catalog/WORD_LESSONS').glob('*.chunk'):
            for item in json.loads('[' + path.read_text('utf8') + ']'):
                if item['title'] in wanted:
                    chapters[item['id']] = item
        self.assertEqual(len(chapters), 28)
        data = load_selected(TREE, set(chapters))
        for cid, lesson in chapters.items():
            with self.subTest(word=lesson['title']):
                self.assertTrue(lesson['optional'])
                questions = data['varied_practice', 'items', cid]
                deps = data['question_dependencies', 'items', cid]
                kind = 'vocab_audio_meaning'
                q = questions['templates'][kind][0]
                key = fingerprint(q)
                self.assertFalse(any(deps[kind][key].values()))
                self.assertIn(key, questions['contexts'])
                self.assertEqual(q['audio_text'], lesson['reading'])
                self.assertEqual(q['answer'], lesson['meaning'])
                self.assertEqual(q['input_mode'], 'choice')
                self.assertEqual(q['practice']['assessed_ids'], [cid])
                self.assertFalse(q['practice']['background_ids'])
                self.assertEqual(q['practice']['target_spans'][0]['quote'], q['prompt'])
                self.assertNotIn(lesson['reading'], q['prompt'] + q['task'])
                self.assertNotIn(q['answer'], q['prompt'] + q['task'])
                self.assertEqual(len(set(q['choices'])), 4)
                self.assertEqual(set(q['choices']), set(q['option_notes']))
                self.assertEqual(set(q['choices']) & set(lesson['accepted_meanings']), {q['answer']})
                distractors = [s for s in q['choices'] if s != q['answer']]
                self.assertLessEqual(len(q['answer']), max(map(len, distractors)))
                self.assertTrue(all(('；' in s) == ('；' in q['answer']) for s in distractors))
                for label in distractors:
                    self.assertIn(label, q['option_notes'][label])
                self.assertIn(q['audio_text'], q['feedback'])
                if lesson['title'] == 'アイデア':
                    kind = 'vocab_reading_choice'
                    self.assertEqual(lesson['title'], lesson['reading'])
                    self.assertNotIn(kind, questions['templates'])
                    self.assertNotIn(kind, deps)
                    for family in ('vocab_meaning', 'vocab_usage', 'vocab_audio_meaning'):
                        question, = questions['templates'][family]
                        self.assertIn(question['answer'], question['choices'])
                        self.assertIn(fingerprint(question), deps[family])

    def test_related_feedback(self):
        cid = 'word:jmdict:1245050:ぐたいてき:jmdict:1245050:sense:1'
        data = load_selected(TREE, {cid})
        item = data['varied_practice', 'items', cid]
        retired = data['varied_practice', 'template_retirements', cid][item['item_fingerprint']]
        # The reading provider owns live variants. Preserve the two original
        # stored templates and their order for historical lookups.
        reading = 'vocab_reading_choice'
        keys = [fingerprint(q) for q in item['templates'][reading]]
        self.assertEqual(keys, [
            'b4ef920d1fe29ccab0516bbd8435ecaf42b4f31bca4881ae78e1e30599418a67',
            '415665f22c41b08632050e0fc43da746c397193678965ad8072f62eab29aa497',
        ])
        self.assertNotIn(reading, retired)
        for name in ('question_readings', 'question_dependencies'):
            self.assertEqual(set(data[name, 'items', cid][reading]), set(keys))
        count = 0
        for kind, templates in item['templates'].items():
            if kind in ('vocab_meaning', reading):
                continue
            for old in templates:
                key = fingerprint(old)
                if key not in retired.get(kind, []):
                    self.assertNotIn('一律是な形容词', old['feedback'])
                    continue
                changed = {'feedback', 'task'} if kind == 'vocab_usage' else {'feedback'}
                target = {k: v for k, v in old.items() if k not in changed}
                current, = [t for t in templates if fingerprint(t) not in retired[kind] and
                            {k: v for k, v in t.items() if k not in changed} == target]
                replacement = fingerprint(current)
                if kind == 'vocab_usage':
                    self.assertNotIn('具体', current['task'] + current['prompt'])
                    self.assertIn(current['prompt'].replace('（　）', '具体的'), current['feedback'])
                    notes = item['contexts'][replacement]['option_notes']
                    self.assertEqual(set(notes), set(current['choices']))
                    self.assertTrue(all(notes.values()))
                    self.assertEqual(current['choices'].count('具体的'), 1)
                else:
                    self.assertEqual(item['contexts'][key], item['contexts'][replacement])
                for name in ('question_readings', 'question_dependencies'):
                    table = data[name, 'items', cid].get(kind, {})
                    self.assertEqual(table.get(key), table.get(replacement))
                count += 1
        self.assertEqual(count, 4)


if __name__ == '__main__':
    unittest.main()
