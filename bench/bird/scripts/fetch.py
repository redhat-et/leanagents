# /// script
# requires-python = ">=3.12"
# ///
"""Download BIRD Mini-Dev (CC BY-SA 4.0) into data/: the questions and the SQLite databases.

The questions are the October 2026 update at a fixed commit. The databases are an 801 MB
archive from the project's own link, and take 1.5 GB after unpacking.

Usage: uv run scripts/fetch.py
"""

import hashlib
import shutil
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
QUESTIONS = "https://huggingface.co/datasets/birdsql/bird_mini_dev"
COMMIT = "5b256b5a9c17478f06ed6912612e9a14d17065c8"
FILES = {
    "questions.jsonl": (
        f"{QUESTIONS}/resolve/{COMMIT}/data/mini_dev_sqlite.jsonl",
        "926af2a0d1b47e5d0d15a7aa8a34d4721007f4550a881555b6a89496b54a2606"),
    "minidev.zip": (
        "https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip",
        "cc48ba16838204e4e214512030cb572eeb5f7bcdd999bae4b9b6ff12ec13b92f"),
}


def download(name: str) -> Path:
    url, expected = FILES[name]
    path = DATA / name
    if not path.exists():
        print(f"downloading {name}", file=sys.stderr)
        part = path.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60) as source, part.open("wb") as target:
            shutil.copyfileobj(source, target)
        part.rename(path)
    with path.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if found != expected:
        sys.exit(f"{path} has an unexpected checksum: {found}")
    return path


def unpack(archive: Path, folder: Path) -> None:
    folder.mkdir()
    with zipfile.ZipFile(archive) as files:
        for member in files.infolist():
            name = Path(member.filename).name
            if name.endswith(".sqlite") and not name.startswith("."):
                with files.open(member) as source, (folder / name).open("wb") as target:
                    shutil.copyfileobj(source, target)
    for path in folder.glob("*.sqlite"):
        # A database in write-ahead mode can't be opened from a read-only folder.
        con = sqlite3.connect(path)
        con.execute("PRAGMA journal_mode = DELETE")
        con.close()


def main() -> None:
    DATA.mkdir(exist_ok=True)
    download("questions.jsonl")
    if not (DATA / "db").exists():
        archive = download("minidev.zip")
        shutil.rmtree(DATA / "db.part", ignore_errors=True)
        unpack(archive, DATA / "db.part")
        (DATA / "db.part").rename(DATA / "db")
        archive.unlink()
    print(f"{len(list((DATA / 'db').glob('*.sqlite')))} databases in {DATA / 'db'}")


if __name__ == "__main__":
    main()
