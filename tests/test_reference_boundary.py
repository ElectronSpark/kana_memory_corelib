import json
from pathlib import Path
import sys
import tempfile
import unittest
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import check_references as checks


class MemoryIndex:
    def __init__(self, raw):
        self.raw = raw

    def read_bytes(self):
        return self.raw.encode()


class ReferenceIndexTests(unittest.TestCase):
    def setUp(self):
        self.items = []
        for i in range(1, 410):
            key = f'C-{i:03}'
            digest = sha256(key.encode()).hexdigest()
            self.items.append(dict(production=False, id=key, access='仅限审慎参考',
                                   archive=f'网页/单项/{key}.zip', format='网页', kind='单项',
                                   main='page', files={'page': digest}, sha256=digest,
                                   manifest=digest, zip_sha256=digest))
        self.raw = json.dumps(dict(production=False, schema=1, policy='review-only',
                                   items=self.items))

    def test_unambiguous_index(self):
        self.assertEqual(checks.load(MemoryIndex(self.raw)), self.items)

    def test_conflicting_production_flags(self):
        for scope, prefix in [('index', '{'), ('record', '"items": [{')]:
            with self.subTest(scope=scope):
                raw = self.raw.replace(prefix, prefix + '"production": true, ', 1)
                self.assertEqual(json.loads(raw), json.loads(self.raw))
                with self.assertRaisesRegex(ValueError, 'Duplicate'):
                    checks.load(MemoryIndex(raw))


class ReferenceTests(unittest.TestCase):
    def test_registry(self):
        from collections import Counter
        self.assertEqual(Counter(i['format'] for i in checks.load()), {'网页':271, '打印':114, '组合包':24})

    def test_renamed_file_and_folders(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'any.dat'
            p.write_bytes(b'allowed')
            checks.check_resources(Path(d))
            denied = {'id':'example', 'zip_sha256':sha256(b'archive').hexdigest(),
                      'files':{'page':sha256(b'body').hexdigest()}}
            with patch.object(checks, 'load', return_value=[denied]):
                for data in (b'body', b'archive'):
                    p.write_bytes(data)
                    with self.assertRaises(ValueError):
                        checks.check_resources(Path(d))
            (Path(d)/'reference-only').mkdir()
            (Path(d)/'reference-only'/'other.txt').write_bytes(b'other')
            with self.assertRaises(ValueError):
                checks.check_resources(Path(d))
