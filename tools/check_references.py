"""Check archived learning materials without rendering or executing any file."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

INDEX = Path(__file__).resolve().parents[1] / "reference-only/learning.json"


def digest(p):
    with p.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate review-only index key")
        obj[key] = value
    return obj


def load(index=INDEX):
    obj = json.loads(index.read_bytes(), object_pairs_hook=_unique_keys)
    items = obj["items"]
    if (obj["schema"] != 1 or obj["policy"] != "review-only" or obj["production"] is not False
            or len(items) != 409 or len({r["id"] for r in items}) != len(items)
            or len({r["sha256"] for r in items}) != len(items)):
        raise ValueError("Review-only index changed; check original receipts")
    for r in items:
        if (r["production"] is not False or r["access"] != "仅限审慎参考"
                or not re.fullmatch(r"C-\d{3}", r["id"])
                or r["archive"] != f'{r["format"]}/{r["kind"]}/{r["id"]}.zip'
                or r["format"] not in {"网页", "打印", "组合包"} or r["kind"] not in {"单项", "整合"}
                or r["files"][r["main"]] != r["sha256"]
                or any(not re.fullmatch("[0-9a-f]{64}", h)
                       for h in [r["manifest"], r["zip_sha256"], *r["files"].values()])):
            raise ValueError("Invalid review-only record")
    return items


def check_archive(base):
    items = load()
    if digest(base / INDEX.name) != digest(INDEX):
        raise ValueError("Index mismatch")
    if {p.relative_to(base).as_posix() for p in base.rglob("*.zip")} != {i["archive"] for i in items}:
        raise ValueError("Missing or extra archive")
    for r in items:
        path = base / r["archive"]
        if path.resolve() != path.absolute() or digest(path) != r["zip_sha256"]:
            raise ValueError(r["id"] + " archive changed")
        with ZipFile(path) as z:
            if len(z.infolist()) != len(r["files"]) or {
                    n: sha256(z.read(n)).hexdigest() for n in z.namelist()} != r["files"]:
                raise ValueError(r["id"] + " member mismatch")
    return len(items)


def check_resources(base):
    blocked = {h: r["id"] for r in load() for h in (r["zip_sha256"], *r["files"].values())}
    if not base.is_dir():
        raise ValueError("Missing resource directory")
    for p in base.rglob("*"):
        if p.is_file():
            key = blocked.get(digest(p))
            if key or "reference-only" in p.relative_to(base).parts:
                raise ValueError(f"Reference-only material in resources: {key or p.name}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    print("Verified review-only archives:", check_archive(cli.parse_args().archive))
