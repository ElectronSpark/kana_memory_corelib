"""Audit the generated resources against the adjacent source tree, read only.

--resources points at the build output. Snapshot drift is reported separately
from malformed input or source/runtime discrepancies, which fail the audit.
"""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

CORE = Path(__file__).resolve().parents[1]
TABLES = ("source", "word", "kana_word")
BRIDGE = "bridge_v1"


def require(test, reason):
    if not test:
        raise ValueError(reason)


def safe_child(root, name):
    path = (root / name).resolve()
    require(path.is_relative_to(root.resolve()), "源清单路径越界")
    return path


def connect(resources, name):
    path = resources / name
    require(not any(Path(str(path)+s).exists() for s in ("-wal", "-journal")), "运行库非静止")
    db = sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    return db


def _reject_constant(value):
    raise ValueError("非法 JSON 常量")


def verify_source(root, docs):
    """Hash the exact ordered UTF-8 literals and files, without writing a joined document."""
    source = {}
    total_bytes = 0
    directories = set()
    for doc in docs:
        name = doc["dir"]
        require(isinstance(name, str) and name not in ("", ".", "..")
                and Path(name).name == name, "教学源目录异常")
        folder = safe_child(root, name)
        require(folder not in directories, name+" 教学源目录重复")
        directories.add(folder)
        manifest_path = safe_child(folder, "manifest.json")
        manifest = json.loads(manifest_path.read_bytes())
        declared = manifest["document"]
        require(type(doc["pieces"]) is int and type(manifest["pieces"]) is int
                and manifest["pieces"] == doc["pieces"]
                and type(doc["bytes"]) is int and type(declared["bytes"]) is int
                and declared["bytes"] == doc["bytes"] and declared["sha256"] == doc["sha256"]
                and isinstance(manifest["parts"], list), name+" 源清单异常")

        digest = sha256()
        size = 0
        files = set()
        # A later file can identify the entire group as array fragments.
        offsets = {}
        for part in manifest["parts"]:
            if isinstance(part, dict) and "text" not in part and isinstance(part.get("file"), str):
                piece = Path(part["file"])
                if piece.suffix == ".chunk" or "first" in part or "count" in part:
                    offsets[piece.parent] = 0
        for index, part in enumerate(manifest["parts"], 1):
            label = f"{name} 第{index}段"
            require(isinstance(part, dict), label+" 声明异常")
            if "text" in part:
                require(set(part) == {"text"} and isinstance(part["text"], str),
                        label+" 内联文本异常")
                data = part["text"].encode("utf-8")
            else:
                piece = Path(part["file"])
                require(not piece.anchor and ".." not in piece.parts, label+" 路径异常")
                path = safe_child(folder, piece)
                require(path != manifest_path and path not in files, label+" 文件重复")
                files.add(path)
                try:
                    data = path.read_bytes()
                except FileNotFoundError:
                    raise ValueError(label+" 源分片缺失") from None
                require(type(part["bytes"]) is int and len(data) == part["bytes"],
                        label+" 源分片字节数不符")
                require(sha256(data).hexdigest() == part["sha256"], label+" 源分片摘要不符")
                if piece.parent in offsets:
                    first, count = part.get("first"), part.get("count")
                    require(type(first) is int and first == offsets[piece.parent]
                            and type(count) is int and count > 0, label+" 数组分片次序异常")
                    # Each chunk contains consecutive elements without the outer brackets.
                    try:
                        actual = len(json.loads("[" + data.decode("utf-8") + "]",
                                                parse_constant=_reject_constant))
                    except ValueError:
                        raise ValueError(label+" 数组分片元素数无法解析") from None
                    require(actual == count, label+" 数组分片元素数不符")
                    offsets[piece.parent] = first + actual
            digest.update(data)
            size += len(data)
        require(len(files) == doc["pieces"], name+" 源分片数量不符")
        require(size == doc["bytes"] and digest.hexdigest() == doc["sha256"],
                name+" 源文档按序还原后字节数或摘要不符")
        source[name] = len(files)
        total_bytes += size
    return source, total_bytes


def verify_source_rows(db, columns, rows):
    """Compare source attribution and terms regardless of storage order."""
    runtime = db.execute("SELECT * FROM source")
    names = [field[0] for field in runtime.description]
    require(len(set(columns)) == len(columns) and Counter(columns) == Counter(names),
            "source 来源列与运行表不一致")
    order = [names.index(name) for name in columns]
    actual = Counter(tuple(row[i] for i in order) for row in runtime)
    require(actual == Counter(map(tuple, rows)), "source 来源记录与运行表不一致")


def collect(resources, core=CORE):
    resources = Path(resources).resolve()
    lex = core / "lexicon_sources/content"
    root = core / "content_sources/full/teaching"
    schema = json.loads((lex/"schema_manifest.json").read_bytes())["tables"]
    meta_rows = [json.loads(line) for part in schema["metadata"]["shards"]
                 for line in safe_child(lex, part).read_bytes().splitlines()]
    meta = dict(meta_rows)
    require(len(meta) == len(meta_rows) == schema["metadata"]["rows"], "词库元数据重复或缺失")
    docs = json.loads((root/"index.json").read_bytes())["documents"]
    stamp = json.loads((resources/"bundled_library.json").read_bytes())
    tables = {}
    with closing(connect(resources, "content.sqlite3")) as db:
        runtime_meta = list(db.execute("SELECT key,value FROM metadata"))
        require(len(runtime_meta) == len(meta) and dict(runtime_meta) == meta,
                "词库快照与源记录不符")
        for name in TABLES:
            spec = schema[name]
            source_rows = [] if name == "source" else None
            n = 0
            for part in spec["shards"]:
                with safe_child(lex, part).open("rb") as stream:
                    for line in stream:
                        row = json.loads(line)
                        require(type(row) is list and len(row) == len(spec["columns"]), name+" 列异常")
                        if source_rows is not None:
                            source_rows.append(row)
                        n += 1
            if source_rows is not None:
                verify_source_rows(db, spec["columns"], source_rows)
            tables[name] = dict(schema=spec["rows"], jsonl=n,
                                runtime=db.execute(f"SELECT count(*) FROM {name}").fetchone()[0])
    source, source_bytes = verify_source(root, docs)
    with closing(connect(resources, "teaching_content.sqlite3")) as db:
        info = dict(db.execute("SELECT key,value FROM metadata"))
        # Same canonical manifest as the app's content_pack.manifest_digest.
        # Source pieces and runtime shards have different units.
        namespaces = list(db.execute("SELECT name,layout,structure_json FROM namespace ORDER BY name"))
        layout = dict((n, mode) for n, mode, _ in namespaces)
        require(len(layout) == len(namespaces), "运行教学命名空间重复")
        counts = dict(db.execute("SELECT namespace,count(*) FROM shard GROUP BY namespace"))
        manifest = []
        for n, mode, structure in namespaces:
            rows = list(db.execute(
                "SELECT shard_key,ordinal,kinds_json,item_fingerprint,size,sha256 "
                "FROM shard WHERE namespace=? ORDER BY ordinal,shard_key", (n,)))
            manifest.append([n, mode, structure, rows])
        digest = sha256(json.dumps(manifest, ensure_ascii=False, separators=(",", ":"),
                                    allow_nan=False).encode("utf-8")).hexdigest()

    return dict(tables=tables, snapshot=json.loads(meta["counts"]),
                teaching_snapshot=json.loads(meta["teaching_content"]), source=source,
                source_bytes=source_bytes,
                layout=layout, declared=json.loads(info["namespaces"]), shards=counts,
                listed={row[0]:len(row[3]) for row in manifest},
                digests=[digest, stamp["teaching_content_sha256"], info["manifest_sha256"], info["content_sha256"]],
                version=stamp["library_version"])


def audit(data):
    warnings = []
    tables = {}
    for name in TABLES:
        row = data["tables"][name]
        n = row["runtime"]
        old = data["snapshot"][name]
        require(type(old) is int and old >= 0, name+" 词库快照缺失或无效")
        require(n == row["schema"] == row["jsonl"] and n > 0, name+" 源清单、JSONL 与运行表不一致")
        tables[name] = dict(row, snapshot=old, delta=n-old)
        if old != n:
            warnings.append(f"{name} 词库快照 {old}，当前 {n}（差值 {n-old:+d}）")
    src, layout, shards = data["source"], data["layout"], data["shards"]
    require(src and BRIDGE not in src and all(type(n) is int and n >= 0 for n in src.values()), "教学源统计不符")
    expected = set(src) | {BRIDGE}
    for label, names in [("命名空间", layout), ("声明", data["declared"]), ("分片", shards)]:
        diff = sorted(expected.symmetric_difference(names))
        require(not diff and len(names) == len(expected), f"运行教学{label}缺失、重复或多出 {diff}")
    require(all(type(n) is int and n > 0 for n in shards.values()), "存在空分片组")
    for name in expected:
        require(data["listed"][name] == shards[name], f"{name} 教学分片总数不符")
    require(set(layout.values()) <= {"whole","sharded"} and layout[BRIDGE] == "sharded",
            "教学布局不符")
    require(all(shards[n] == 1 for n in src if layout[n] == "whole"), "整份教学文档分片异常")
    regular = sum(shards[name] for name in src)
    actual, stamp, manifest, content = data["digests"]
    require(actual == stamp == manifest == content and len(stamp) == 64,
            "运行教学分片清单摘要与随包标记不符")
    snapshot = data["teaching_snapshot"]
    total = regular + shards[BRIDGE]
    for key, current in (("namespaces", len(layout)), ("shards", total), ("content_sha256", stamp)):
        old = snapshot[key]
        valid = (type(old) is int and old > 0) if type(current) is int else (
            isinstance(old, str) and len(old) == 64 and set(old) <= set("0123456789abcdef"))
        require(valid, "教学快照字段无效 "+key)
        if old != current:
            warnings.append(f"词库内教学快照 {key} 为 {old}，运行库为 {current}")
    teaching_source = dict(namespaces=len(src), declared_pieces=sum(src.values()))
    if "source_bytes" in data:
        teaching_source.update(verified_pieces=sum(src.values()), verified_bytes=data["source_bytes"])
    return dict(version=data["version"], status="stale_snapshot" if warnings else "consistent",
                warnings=warnings, tables=tables, teaching_snapshot=snapshot,
                teaching_source=teaching_source,
                runtime=dict(namespaces=len(layout), layouts=dict(Counter(layout.values())),
                             source_shards=regular, bridge_v1=shards[BRIDGE], total_shards=total, sha256=stamp))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--core", type=Path, default=CORE)
    cli.add_argument("--resources", type=Path, required=True)
    args = cli.parse_args()
    try:
        print(json.dumps(audit(collect(args.resources, args.core)), ensure_ascii=False, indent=2))
    except (KeyError, TypeError, ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps(dict(status="error", reason=f"{type(exc).__name__} {exc}"), ensure_ascii=False))
        raise SystemExit(1)
