"""Verify the SNAP CollegeMsg archive and assign stable, one-based row IDs."""

import argparse
import csv
import gzip
import hashlib
import shutil
import tempfile
import urllib.request
from pathlib import Path

from data import HEADER

URL = "https://snap.stanford.edu/data/CollegeMsg.txt.gz"
SHA256 = "50ae2d98ed3bad9ddb18dbd495a89e5e10cfb8f7e86932827db29fc41b41f9fa"
EXPECTED = (59_835, 1_899)  # Events, distinct users.


def verify(source: Path) -> None:
    with source.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != SHA256:
        raise ValueError(f"{source}: SHA-256 mismatch (got {actual}, expected {SHA256})")


def fetch(source: Path) -> None:
    """Only publish a new cached archive after its digest matches."""
    source.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=source.parent) as tmp:
        archive = Path(tmp) / "download.gz"
        with urllib.request.urlopen(URL, timeout=60) as response, archive.open("wb") as file:
            shutil.copyfileobj(response, file)
        verify(archive)
        archive.replace(source)


def prepare(source: Path, output: Path) -> None:
    if source.resolve() == output.resolve():
        raise ValueError("the archive and output CSV must have different paths")
    if source.exists():
        verify(source)
    else:
        fetch(source)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "events.csv"
        users = set()
        count = 0
        with gzip.open(source, "rt", encoding="ascii") as lines, staged.open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(HEADER)
            for count, line in enumerate(lines, 1):
                src, dst, ts = map(int, line.split())
                users.update((src, dst))
                writer.writerow((count, src, dst, ts))
        if (count, len(users)) != EXPECTED:
            raise ValueError(f"unexpected CollegeMsg size: {count} events, {len(users)} users")
        staged.replace(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="local .gz file, fetched if missing")
    parser.add_argument("--output", type=Path, required=True, help="normalized events CSV")
    args = parser.parse_args()
    try:
        prepare(args.source, args.output)
    except (OSError, ValueError, EOFError) as exc:
        parser.error(str(exc))
    print(f"{args.output}: {EXPECTED[0]} events, {EXPECTED[1]} users")


if __name__ == "__main__":
    main()
