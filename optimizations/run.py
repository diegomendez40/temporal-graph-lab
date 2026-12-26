"""Export raw and summarized two-hop pairs with the experiment 01 CSV contract."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from time import perf_counter

from bench.compare import compare_files

VARIANTS = ("strict", "day", "extrema")


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--events", type=Path, required=True, help="normalized events CSV")
    parser.add_argument("--out", type=Path, required=True, help="experiment 02 output root")
    parser.add_argument("--engine", choices=["postgres", "neo4j"], required=True)
    return parser


def connect(engine):
    if engine == "postgres":
        from optimizations import postgres
        return postgres.connect()
    if engine == "neo4j":
        from optimizations import graph
        return graph.connect()
    raise ValueError(f"Unknown engine {engine}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(db, path):
    start = perf_counter()
    events = db.load(path)
    loaded = perf_counter()
    links = db.build()
    built = perf_counter()
    return {
        "version": db.version,
        "events": events,
        "links": links,
        "load_or_verify_seconds": loaded - start,
        "build_seconds": built - loaded,
    }


def counterexample(db):
    """Same extrema and multiplicities, different answers under a bounded wait."""
    cases = []
    for middle in (100_000, 5_000):
        first = [0, middle, 200_000]
        result = db.boundary(first, 100_001)
        expected = (0, 200_000, 3, 100_001, 100_001, True, middle == 100_000, True)
        if result != expected:
            raise ValueError(f"unexpected boundary result for {first}: {result}")
        cases.append({
            "first_leg": first,
            "second_leg": [100_001],
            "strict": result[5],
            "day": result[6],
            "extrema": result[7],
        })
    return cases


def export(path, pairs):
    start = perf_counter()
    count = 0
    previous = None
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["src", "dst"])
        for pair in pairs:
            if pair[0] == pair[1] or (previous is not None and pair <= previous):
                raise ValueError(f"invalid or unordered pair {pair} in {path}")
            previous = pair
            writer.writerow(pair)
            count += 1
    return {
        "pairs": count,
        "query_fetch_write_seconds": perf_counter() - start,
        "sha256": digest(path),
    }


def run(events, out, engine):
    directory = out / engine
    directory.mkdir(parents=True, exist_ok=True)
    verification = directory / "verification.json"
    verification.unlink(missing_ok=True)
    with connect(engine) as db:
        stats = prepare(db, events)
        stats["events_sha256"] = digest(events)
        stats["counterexample"] = counterexample(db)
        for name in VARIANTS:
            stats[name] = export(directory / f"{name}.csv", db.export(name))
        stats["comparison"] = compare_files(directory / "strict.csv", directory / "extrema.csv")
        if not stats["comparison"]["equal"]:
            raise ValueError("the ordered strict and extrema pair sets differ")
    verification.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(f"{engine}: {stats['strict']['pairs']} strict pairs, {stats['day']['pairs']} bounded")


if __name__ == "__main__":
    args = arguments(__doc__).parse_args()
    run(args.events, args.out, args.engine)
