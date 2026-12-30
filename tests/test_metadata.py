"""No bundled databases or installed app required."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
from tempfile import TemporaryDirectory
import unittest

checker = runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/check_metadata.py"))
audit = checker["audit"]


class MetadataTest(unittest.TestCase):
    def setUp(self):
        names = ["regular", "bridge_v1"]
        tables = {n:dict(schema=3, jsonl=3, runtime=3) for n in checker["TABLES"]}
        self.data = dict(tables=tables, snapshot={n:3 for n in tables},
                         source={"regular":5}, declared=names,
                         layout={"regular":"whole", "bridge_v1":"sharded"},
                         shards={"regular":1, "bridge_v1":2},
                         listed={"regular":1, "bridge_v1":2},
                         digests=["a"*64]*4, version="example",
                         teaching_snapshot=dict(namespaces=2, shards=3, content_sha256="a"*64))

    def test_fresh_snapshot(self):
        result = audit(self.data)
        self.assertEqual(result["status"], "consistent")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["teaching_source"]["declared_pieces"], 5)
        self.assertEqual(result["runtime"]["total_shards"], 3)

    def test_old_snapshot_is_reported_separately(self):
        self.data["snapshot"] = dict.fromkeys(self.data["tables"], 1)
        self.data["teaching_snapshot"].update(namespaces=1, shards=1, content_sha256="b"*64)
        result = audit(self.data)
        self.assertEqual(result["status"], "stale_snapshot")
        self.assertEqual(len(result["warnings"]), 6)
        self.assertEqual(result["tables"]["source"]["delta"], 2)

    def test_missing_row(self):
        self.data["tables"]["word"]["runtime"] -= 1
        with self.assertRaisesRegex(ValueError, "word"):
            audit(self.data)

    def test_missing_namespace(self):
        self.data["layout"].pop("bridge_v1")
        with self.assertRaisesRegex(ValueError, "bridge_v1"):
            audit(self.data)

    def test_duplicate_declaration(self):
        self.data["declared"].append("bridge_v1")
        with self.assertRaisesRegex(ValueError, "重复"):
            audit(self.data)

    def test_missing_shard(self):
        for name in self.data["shards"]:
            with self.subTest(name=name):
                altered = deepcopy(self.data)
                altered["shards"][name] -= 1
                with self.assertRaisesRegex(ValueError, "分片"):
                    audit(altered)

    def test_missing_snapshot_field(self):
        del self.data["teaching_snapshot"]["namespaces"]
        with self.assertRaisesRegex(KeyError, "namespaces"):
            audit(self.data)

    def test_digest_drift(self):
        for i in range(4):
            with self.subTest(i=i):
                altered = deepcopy(self.data)
                altered["digests"][i] = "0"*64
                with self.assertRaisesRegex(ValueError, "摘要"):
                    audit(altered)


class SourceRowsTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE source(terms, name, edition)")
        self.columns = ["name", "edition", "terms"]
        self.rows = [[f"calendar-{i}", "v1", None] for i in range(4)]
        self.rows.append(["dictionary", "v2", "lookup only"])
        self.db.executemany("INSERT INTO source(name, edition, terms) VALUES (?,?,?)",
                            reversed(self.rows))
        self.db.commit()

    def test_reordered_rows_and_columns(self):
        checker["verify_source_rows"](self.db, self.columns, self.rows)

    def test_missing_or_duplicate_terms_column(self):
        for columns in (["name", "edition", "url"], ["name", "edition", "edition"]):
            with self.subTest(columns=columns), self.assertRaisesRegex(ValueError, "source"):
                checker["verify_source_rows"](self.db, columns, self.rows)

    def test_same_count_changed_evidence(self):
        for field, name in [("edition", "calendar-2"), ("terms", "dictionary")]:
            with self.subTest(field=field):
                self.db.execute(f"UPDATE source SET {field} = 'changed' WHERE name = ?", (name,))
                with self.assertRaisesRegex(ValueError, "source"):
                    checker["verify_source_rows"](self.db, self.columns, self.rows)
                self.db.rollback()

    def test_duplicate_multiplicity(self):
        self.db.execute("INSERT INTO source SELECT * FROM source WHERE name = 'calendar-0'")
        with self.assertRaisesRegex(ValueError, "source"):
            checker["verify_source_rows"](self.db, self.columns, self.rows + [self.rows[1]])


class SourcePiecesTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.core = Path(tmp.name)
        self.root = self.core/"content_sources/full/teaching"
        self.folder = self.root/"regular"
        self.folder.mkdir(parents=True)
        self.files = [self.folder/"text-000.txt", self.folder/"text-001.txt"]
        parts = [{"text": "[\r\n"}]
        for path, data in zip(self.files, [b"11", b"22"]):
            path.write_bytes(data)
            parts.extend([dict(file=path.name, bytes=len(data), sha256=sha256(data).hexdigest()),
                          {"text": ","}])
        parts[-1]["text"] = ',"甲"]'
        self.raw = '[\r\n11,22,"甲"]'.encode("utf-8")
        record = dict(bytes=len(self.raw), sha256=sha256(self.raw).hexdigest())
        self.doc = dict(dir="regular", file="regular.json", pieces=2, **record)
        self.manifest = dict(document=record, pieces=2, parts=parts)
        self.write_manifest()
        (self.root/"index.json").write_bytes(json.dumps(dict(documents=[self.doc])).encode())

    def write_manifest(self):
        (self.folder/"manifest.json").write_bytes(json.dumps(self.manifest).encode())

    def verify(self):
        return checker["verify_source"](self.root, [self.doc])

    def test_corrupt_or_missing_piece_with_unchanged_manifest(self):
        for data, reason in [(b"3", "分片字节数"), (b"33", "分片摘要"), (None, "分片缺失")]:
            with self.subTest(data=data):
                if data is None:
                    self.files[0].unlink()
                else:
                    self.files[0].write_bytes(data)
                with self.assertRaisesRegex(ValueError, reason):
                    self.verify()

    def test_order_and_literal_bytes_are_part_of_document(self):
        parts = self.manifest["parts"]
        parts[1], parts[3] = parts[3], parts[1]
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "按序还原"):
            self.verify()
        parts[1], parts[3] = parts[3], parts[1]
        parts[0]["text"] = "[\n"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "按序还原"):
            self.verify()

    def test_array_offsets_checked_even_with_intact_bytes(self):
        parts = self.manifest["parts"]
        parts[1].update(first=0, count=1)
        parts[3].update(first=1, count=1)
        self.write_manifest()
        self.assertEqual(self.verify(), ({"regular": 2}, len(self.raw)))
        parts[3]["first"] = 2
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "次序"):
            self.verify()

        parts[1]["count"] = 2
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "第2段.*元素数"):
            self.verify()

    def test_array_offsets_required_for_every_file_in_group(self):
        parts = self.manifest["parts"]
        for marked in (3, 1):
            with self.subTest(marked=marked):
                parts[marked].update(first=0, count=1)
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, "数组分片"):
                    self.verify()
                del parts[marked]["first"], parts[marked]["count"]

    def test_array_count_uses_top_level_elements(self):
        data = b'[1,2],{"key":"a,b"}'
        self.files[0].write_bytes(data)
        parts = self.manifest["parts"]
        parts[1].update(first=0, count=2, bytes=len(data), sha256=sha256(data).hexdigest())
        parts[3].update(first=2, count=1)
        raw = self.raw.replace(b"11", data)
        record = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
        self.doc.update(record)
        self.manifest["document"].update(record)
        self.write_manifest()
        self.assertEqual(self.verify(), ({"regular": 2}, len(raw)))

        parts[3]["count"] = 2
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "第4段.*元素数"):
            self.verify()

    def test_duplicate_or_escaping_piece(self):
        for file, reason in [("text-000.txt", "重复"), ("../outside.txt", "路径")]:
            with self.subTest(file=file):
                self.manifest["parts"][3]["file"] = file
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, reason):
                    self.verify()

    def test_document_size_and_file_count(self):
        for key in ("bytes", "pieces"):
            with self.subTest(key=key):
                altered = dict(self.doc)
                altered[key] += 1
                with self.assertRaisesRegex(ValueError, "源清单"):
                    checker["verify_source"](self.root, [altered])
        self.doc["pieces"] = self.manifest["pieces"] = 3
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "数量"):
            self.verify()

    def test_collect_checks_disk_before_reporting_snapshot_drift(self):
        resources = self.core/"resources"
        resources.mkdir()
        # Two source files in one whole namespace. Bridge rows are runtime only.
        rows = [["bridge_v1", "sharded", "{}", []], ["regular", "whole", "{}", []]]
        with closing(sqlite3.connect(resources/"teaching_content.sqlite3")) as db:
            db.execute("CREATE TABLE namespace(name,layout,structure_json)")
            db.execute("CREATE TABLE shard(namespace,shard_key,ordinal,kinds_json,item_fingerprint,size,sha256)")
            for name, layout, structure, items in rows:
                db.execute("INSERT INTO namespace VALUES (?,?,?)", (name, layout, structure))
                for i in range(1 if layout == "whole" else 2):
                    item = [str(i), i, "[]", "", 2, sha256(b"{}").hexdigest()]
                    items.append(item)
                    db.execute("INSERT INTO shard VALUES (?,?,?,?,?,?,?)", [name, *item])
            digest = sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
            db.execute("CREATE TABLE metadata(key,value)")
            db.executemany("INSERT INTO metadata VALUES (?,?)", [
                ("namespaces", json.dumps(["regular", "bridge_v1"])),
                ("manifest_sha256", digest), ("content_sha256", digest)])
            db.commit()
        stamp = dict(teaching_content_sha256=digest, library_version="example")
        (resources/"bundled_library.json").write_bytes(json.dumps(stamp).encode())
        lex = self.core/"lexicon_sources/content"
        lex.mkdir(parents=True)
        snapshot = dict(namespaces=2, shards=1, content_sha256=digest)
        meta = [["counts", json.dumps(dict.fromkeys(checker["TABLES"], 1))],
                ["teaching_content", json.dumps(snapshot)]]
        tables = {}
        with closing(sqlite3.connect(resources/"content.sqlite3")) as db:
            for name in (*checker["TABLES"], "metadata"):
                records = meta if name == "metadata" else [["a", "b"]]
                filename = name+".jsonl"
                tables[name] = dict(shards=[filename], columns=["key", "value"], rows=len(records))
                (lex/filename).write_bytes(b"".join(json.dumps(r).encode()+b"\n" for r in records))
                db.execute(f"CREATE TABLE {name}(key,value)")
                db.executemany(f"INSERT INTO {name} VALUES (?,?)", records)
            db.commit()
        (lex/"schema_manifest.json").write_bytes(json.dumps(dict(tables=tables)).encode())

        result = audit(checker["collect"](resources, self.core))
        self.assertEqual(result["status"], "stale_snapshot")
        self.assertEqual(len(result["warnings"]), 1)
        self.assertEqual(result["teaching_source"], dict(namespaces=1, declared_pieces=2,
                                                        verified_pieces=2, verified_bytes=len(self.raw)))
        self.assertEqual(result["runtime"]["source_shards"], 1)
        self.assertEqual(result["runtime"]["bridge_v1"], 2)
        self.assertEqual(result["runtime"]["total_shards"], 3)
        with closing(sqlite3.connect(resources/"content.sqlite3")) as db:
            db.execute("UPDATE source SET value = 'changed'")
            db.commit()
            with self.assertRaisesRegex(ValueError, "source"):
                checker["collect"](resources, self.core)
            db.execute("UPDATE source SET value = 'b'")
            db.commit()
        self.files[1].write_bytes(b"77")
        with self.assertRaisesRegex(ValueError, "分片摘要"):
            checker["collect"](resources, self.core)


if __name__ == "__main__":
    unittest.main()
