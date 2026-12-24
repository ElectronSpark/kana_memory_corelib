"""Inspect selected vocabulary replacements and their historical bindings, offline."""
from pathlib import Path
import argparse
import hashlib
import json
from content_source_split import parse_manifest, read_index

TREE = Path(__file__).resolve().parents[1] / 'content_sources/full/teaching'


def checksum(b):
    return hashlib.sha256(b).hexdigest()


def fingerprint(value):
    return checksum(json.dumps(value, ensure_ascii=False, sort_keys=True,
                               separators=(',', ':'), allow_nan=False).encode())


def require(ok, where):
    if not ok:
        raise ValueError(where)


def load_selected(tree, ids):
    index = {x['dir']: x for x in read_index(tree)}
    selected = {}
    for ns in ('varied_practice', 'question_dependencies', 'question_readings'):
        root = tree / ns
        manifest = parse_manifest((root / 'manifest.json').read_bytes())
        header = index[ns]
        require(all(header[k] == manifest['document'][k] for k in ('sha256', 'bytes'))
                and manifest['pieces'] == header['pieces'], ns + ' index')
        for q in manifest['parts']:
            if q.get('key') not in ids:
                continue
            table = q['file'].split('/')[0]
            if table in ('items', 'template_retirements'):
                raw = (root / q['file']).read_bytes()
                require(checksum(raw) == q['sha256'] and len(raw) == q['bytes'], q['file'])
                selected[ns, table, q['key']] = json.loads(raw)
    return selected


def check_pair(old, new, contexts, deps, readings):
    require(old['prompt'] == new['prompt'] and old['practice'] == new['practice'], 'changed cue')
    require(old['input_mode'] == new['input_mode'] == 'choice', 'input mode')
    require(old['feedback'] != new['feedback'] and new['feedback'].strip(), 'feedback')
    before, after = map(fingerprint, (old, new))
    for side in (deps, readings):
        require(side[before] == side[after], 'side binding')
    for q, h in ((old, before), (new, after)):
        labels = q['choices']
        require(len(labels) == len(set(labels)) == 4 and q['answer'] in labels, 'choices')
        notes = contexts[h]['option_notes']
        require(set(labels) == set(notes) and all(s.strip() for s in notes.values()), 'option notes')
        prompt = q['prompt']
        for span in q['practice']['target_spans']:
            require(prompt[span['start']:span['end']] == span['quote'], 'target span')
        for start, end, yomi, idx in readings[h]['fields']['prompt']:
            require(0 <= start < end <= len(prompt) and yomi and
                    -1 <= idx < len(readings[h].get('ids', [])), 'reading span')
    if new['practice']['task_family'] == 'word_in_context':
        for span in new['practice']['target_spans']:
            require(all(span['quote'] not in label for label in new['choices']), 'written gloss')
    return before, after


def check(ids, tree=TREE):
    data = load_selected(tree, ids)
    records = []
    kind = 'vocab_meaning'
    for cid in sorted(ids):
        item = data['varied_practice', 'items', cid]
        retired = data['varied_practice', 'template_retirements', cid][item['item_fingerprint']][kind]
        templates = item['templates'][kind]
        keys = [fingerprint(q) for q in templates]
        require(len(keys) == len(set(keys)) and set(retired) <= set(keys), cid)
        for h in retired:
            pos = keys.index(h)
            old = templates[pos]
            matches = [(i, q) for i, q in enumerate(templates) if keys[i] not in retired
                       and q['practice']['context_id'] == old['practice']['context_id']]
            require(len(matches) == 1, cid + ' replacement count')
            current, new = matches[0]
            before, after = check_pair(old, new, item['contexts'],
                                       data['question_dependencies', 'items', cid][kind],
                                       data['question_readings', 'items', cid][kind])
            records.append(dict(course_id=cid, kind=kind, old=pos, new=current,
                                before=before, after=after, answer=new['answer']))
    return records


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('course_ids', nargs='+')
    args = parser.parse_args()
    print(json.dumps(check(set(args.course_ids)), ensure_ascii=False, indent=2))
