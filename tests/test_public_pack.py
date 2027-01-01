import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import build_public_pack as builder
from tools import content_source_split as splitter


class PackagingReached(Exception):
    pass


class PublicPackSideFiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "content_sources/full/side_files"
        self.resources = self.root / "resources"
        self.resources.mkdir()
        db = sqlite3.connect(self.resources / "content.sqlite3")
        try:
            db.execute("PRAGMA user_version=2")
        finally:
            db.close()
        self.files = {}
        for name in ("card_quote_readings", "learning_material_review"):
            data = ('{"%s":[2]}' % name).encode()
            splitter.split_document(data, self.source / name, workers=1)
            path = self.resources / (name + ".json")
            path.write_bytes(data)
            self.files[name] = path
        self.packager = Mock()
        self.packager.package.side_effect = PackagingReached

    def run_entry(self, output):
        argv = ["build_public_pack", "--output", str(self.root / output),
                "--resources-out", str(self.resources), "--library-version", "test",
                "--edition", "2"]
        modules = {"package_library_pack": self.packager, "check_references": Mock()}
        with (patch.object(sys, "argv", argv), patch.object(sys, "path", sys.path.copy()),
              patch.dict(sys.modules, modules), patch.object(builder, "REPO_ROOT", self.root),
              patch.object(builder, "resolve_app_repo", return_value=self.root / "stub"),
              patch.object(builder, "output_path", side_effect=lambda path: path),
              patch.object(builder, "materialize_resources")):
            builder.main()

    def test_matching_pair_reaches_packager_with_source(self):
        with self.assertRaises(PackagingReached):
            self.run_entry("matching")
        self.packager.package.assert_called_once()
        self.assertEqual(self.packager.package.call_args.kwargs["side_files_source"], self.source)

    def test_missing_source_manifest_blocks_matching_output(self):
        name = "learning_material_review"
        (self.source / name / splitter.MANIFEST_NAME).unlink()
        with self.assertRaisesRegex(ValueError, name):
            self.run_entry("missing_manifest")
        self.packager.package.assert_not_called()

    def test_rejects_wrong_edition_or_missing_file_before_packaging(self):
        for name, path in self.files.items():
            original = path.read_bytes()
            for issue in ("wrong", "missing"):
                with self.subTest(name=name, issue=issue):
                    try:
                        if issue == "wrong":
                            path.write_bytes(original.replace(b"[2]", b"[1]"))
                        else:
                            path.unlink()
                        with self.assertRaisesRegex(ValueError, name):
                            self.run_entry(name + issue)
                        self.packager.package.assert_not_called()
                    finally:
                        path.write_bytes(original)
