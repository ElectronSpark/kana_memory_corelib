"""Materialize runtime resources and package a .kmlib core library pack from kana_memory_corelib."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

if __package__:
    from . import content_source_split as splitter
else:
    import content_source_split as splitter

REPO_ROOT = Path(__file__).resolve().parents[1]
SIDE_DOCUMENTS = ("card_quote_readings", "learning_material_review")


def restore_sqlite_from_jsonl(src_dir: Path, dst_db: Path) -> None:
    manifest = json.loads((src_dir / "schema_manifest.json").read_text(encoding="utf-8"))
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    if dst_db.exists():
        dst_db.unlink()
    conn = sqlite3.connect(str(dst_db))
    conn.execute("PRAGMA journal_mode=MEMORY")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute(f"PRAGMA user_version={int(manifest['user_version'])}")
    for item in manifest["ddl"]:
        if item["type"] == "table":
            conn.execute(item["sql"])
    for tname, tinfo in manifest["tables"].items():
        placeholders = ",".join("?" for _ in tinfo["columns"])
        sql = f"INSERT INTO {tname} VALUES({placeholders})"
        for sname in tinfo["shards"]:
            batch = []
            with (src_dir / sname).open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        batch.append(json.loads(line))
            if batch:
                conn.executemany(sql, batch)
    for item in manifest["ddl"]:
        if item["type"] != "table":
            conn.execute(item["sql"])
    conn.commit()
    conn.execute("VACUUM")
    conn.close()


def resolve_app_repo(explicit: Path | None) -> Path:
    expected = REPO_ROOT.parent / "app"
    cand = (explicit or expected).absolute()
    if cand != expected or cand.resolve() != expected or not (cand / "app/src/kanamemory").is_dir():
        raise SystemExit("Expected the sibling app repository")
    return cand


def output_path(path: Path) -> Path:
    workspace = REPO_ROOT.parent
    base = Path(os.environ.get("KM_BUILD_ROOT") or workspace.parent / "KanaMemory-Build").absolute()
    dest = path.absolute()
    if (base.resolve() != base or base == workspace or workspace in base.parents or
            base in workspace.parents or dest.resolve() != dest or base not in dest.parents or
            dest.exists() or dest.is_symlink() or dest.is_junction()):
        raise SystemExit("Use fresh, independent directories below the external build root")
    return dest


def materialize_resources(app_repo: Path, resources_dir: Path, work_dir: Path) -> dict:
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    sys.path.insert(0, str(app_repo / "app/src"))
    sys.path.insert(0, str(app_repo / "tools"))

    resources_dir.mkdir(parents=True, exist_ok=False)

    teaching_json = work_dir / ".teaching_json"
    teaching_json.mkdir(parents=True, exist_ok=False)

    try:
        splitter.join_all(REPO_ROOT / "content_sources/full/teaching", teaching_json, overwrite=True)
        for name in SIDE_DOCUMENTS:
            splitter.join_document(
                REPO_ROOT / "content_sources/full/side_files" / name,
                resources_dir / f"{name}.json",
                overwrite=True,
            )
        restore_sqlite_from_jsonl(REPO_ROOT / "lexicon_sources/content", resources_dir / "content.sqlite3")
        for db_stem in ("sentence_annotations", "lexical_sentence_review", "natural_translations", "order_translations"):
            restore_sqlite_from_jsonl(REPO_ROOT / "annotation_sources" / db_stem, resources_dir / f"{db_stem}.sqlite3")

        # Deep validation may import question grading, which initializes the
        # catalogue before the first teaching database exists. Keep this first
        # pass separate so Bridge loads its catalogue from the completed file.
        t_info = json.loads(subprocess.check_output([
            sys.executable, "-B", "-X", "utf8", str(app_repo / "tools/build_teaching_content.py"),
            str(teaching_json), str(resources_dir / "teaching_content.sqlite3"),
            "--profile", "personal", "--layout", "sharded",
        ]))
        shutil.copy2(REPO_ROOT / "NOTICE.txt", resources_dir / "NOTICE.txt")
        shutil.copytree(REPO_ROOT / "media", resources_dir / "media")
        shutil.copytree(REPO_ROOT / "glyph_origins", resources_dir / "glyph_origins")
        shutil.copytree(REPO_ROOT / "source_bundles", resources_dir / "source_bundles")
        bridge = REPO_ROOT / "content_sources/bridge/v1"
        if not bridge.is_dir():
            raise FileNotFoundError("Required bridge/v1 input missing")
        from compile_bridge import rebuild
        t_info = rebuild(bridge, teaching_json, resources_dir, ledger=REPO_ROOT / "tools/bridge_id_history.json")
        return t_info
    finally:
        shutil.rmtree(teaching_json, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-repo", type=Path, default=None,
                        help="Path to Kana_memory public application repository")
    parser.add_argument("--output", type=Path, required=True,
                        help="Output directory for built .kmlib pack and GPL source bundle")
    parser.add_argument("--resources-out", type=Path, default=None,
                        help="Optional persistent directory to keep materialized runtime resources (for full APK/desktop build)")
    parser.add_argument("--stamp-resources", action="store_true",
                        help="Write bundled_library.json stamp into --resources-out after packaging .kmlib")
    parser.add_argument("--library-version", required=True)
    parser.add_argument("--edition", type=int, required=True)
    args = parser.parse_args()

    app_repo = resolve_app_repo(args.app_repo)
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    sys.path.insert(0, str(app_repo / "app/src"))
    sys.path.insert(0, str(app_repo / "tools"))
    import package_library_pack

    if args.edition < 1:
        parser.error("Edition must be positive; use builder/build.py for configured defaults")
    out_dir = output_path(args.output)
    keep_resources = args.resources_out is not None
    resources_dir = output_path(args.resources_out) if keep_resources else (out_dir / ".staging_resources")
    if keep_resources and (out_dir == resources_dir or out_dir in resources_dir.parents or resources_dir in out_dir.parents):
        parser.error("Resources and distribution paths must be disjoint")
    out_dir.mkdir(parents=True, exist_ok=False)

    with redirect_stdout(sys.stderr):
        materialize_resources(app_repo, resources_dir, out_dir)
    from check_references import check_resources
    check_resources(resources_dir)
    side_files_source = REPO_ROOT / "content_sources/full/side_files"
    for name in SIDE_DOCUMENTS:
        problems = splitter.verify_document(side_files_source / name, resources_dir / f"{name}.json")
        if problems:
            raise ValueError(f"{name}.json: {problems[0]}")
    result = package_library_pack.package(
        resources_dir,
        out_dir,
        library_version=args.library_version,
        edition=args.edition,
        stamp_resources=resources_dir if (keep_resources and args.stamp_resources) else None,
        side_files_source=side_files_source,
    )
    pack_path = Path(result["path"])
    digest = hashlib.sha256(pack_path.read_bytes()).hexdigest()
    (pack_path.parent / (pack_path.name + ".sha256.txt")).write_text(f"{digest}  {pack_path.name}\n", encoding="utf-8")

    ekho_src = REPO_ROOT / "source_bundles/chinese-audio-cantonese-ekho-source.zip"
    ekho_dst = pack_path.parent / ekho_src.name
    shutil.copy2(ekho_src, ekho_dst)
    ekho_sha = hashlib.sha256(ekho_dst.read_bytes()).hexdigest()
    (pack_path.parent / (ekho_dst.name + ".sha256.txt")).write_text(f"{ekho_sha}  {ekho_dst.name}\n", encoding="utf-8")

    if not keep_resources:
        shutil.rmtree(resources_dir, ignore_errors=True)

    print(json.dumps({
        **result,
        "pack_sha256": digest,
        "ekho_source_bundle": str(ekho_dst),
        "resources_out": str(resources_dir) if keep_resources else None,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
