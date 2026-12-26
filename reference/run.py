"""Export ordered, distinct two-hop pairs with Python and in-memory SQLite."""

import argparse
import csv
import json
import platform
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from time import perf_counter

from data import Event, read_events

Pair = tuple[int, int]

# Fixed query fragments, never supplied by the caller.
PREDICATES = {
    "static": "1",
    "strict": "y.ts > x.ts",
    "day": "y.ts > x.ts AND y.ts <= x.ts + 86400",
}

SQL = """SELECT DISTINCT x.src AS src, y.dst AS dst
FROM events AS x JOIN events AS y ON x.dst = y.src
WHERE x.src <> x.dst AND y.src <> y.dst AND x.src <> y.dst
  AND {predicate}
ORDER BY x.src, y.dst;
"""


def python_pairs(outgoing: dict[int, list[Pair]], variant: str) -> list[Pair]:
    """Enumerate event pairs independently of the SQL predicates."""
    if variant not in PREDICATES:
        raise ValueError(f"unknown variant: {variant}")
    pairs = set()
    for a, first_hops in outgoing.items():
        for b, t1 in first_hops:
            if a == b:
                continue
            for c, t2 in outgoing.get(b, ()):
                if c == a or c == b:
                    continue
                delay = t2 - t1
                if (
                    variant == "static"
                    or (variant == "strict" and delay > 0)
                    or (variant == "day" and 1 <= delay <= 86_400)
                ):
                    pairs.add((a, c))
    return sorted(pairs)


def export(path: Path, pairs: list[Pair], query_seconds: float) -> dict:
    start = perf_counter()
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("src", "dst"))
        writer.writerows(pairs)
    return {
        "pairs": len(pairs),
        "query_seconds": query_seconds,
        "export_seconds": perf_counter() - start,
    }


def run_python(events: list[Event], out: Path) -> dict:
    start = perf_counter()
    outgoing = defaultdict(list)
    for _, src, dst, ts in events:
        outgoing[src].append((dst, ts))
    stats = {"load_seconds": perf_counter() - start, "version": platform.python_version()}
    for variant in PREDICATES:
        start = perf_counter()
        pairs = python_pairs(outgoing, variant)
        stats[variant] = export(out / f"{variant}.csv", pairs, perf_counter() - start)
    return stats


def run_sqlite(events: list[Event], out: Path) -> dict:
    with closing(sqlite3.connect(":memory:")) as db:
        start = perf_counter()
        db.execute("CREATE TABLE events (event_id INTEGER PRIMARY KEY, src INT, dst INT, ts INT)")
        with db:
            db.executemany("INSERT INTO events VALUES (?, ?, ?, ?)", events)
        stats = {"version": sqlite3.sqlite_version, "load_seconds": perf_counter() - start}

        start = perf_counter()
        db.execute("CREATE INDEX outgoing ON events (src, ts, dst)")
        stats["index_seconds"] = perf_counter() - start
        for variant, predicate in PREDICATES.items():
            query = SQL.format(predicate=predicate)
            plan = db.execute("EXPLAIN QUERY PLAN " + query).fetchall()
            (out / f"{variant}.sql").write_text(query, encoding="utf-8")
            (out / f"{variant}.plan.txt").write_text(
                "".join(f"{row_id} {parent} {detail}\n" for row_id, parent, _, detail in plan),
                encoding="utf-8",
            )
            start = perf_counter()
            pairs = db.execute(query).fetchall()
            stats[variant] = export(out / f"{variant}.csv", pairs, perf_counter() - start)
    return stats


def run(events_path: Path, out: Path) -> None:
    """Parse once. Query times include sorting and fetching all rows, excluding CSV output."""
    start = perf_counter()
    events = read_events(events_path)
    parse_seconds = perf_counter() - start
    for name, engine in (("python", run_python), ("sqlite", run_sqlite)):
        directory = out / name
        directory.mkdir(parents=True, exist_ok=True)
        stats = engine(events, directory)
        stats.update(events=len(events), parse_seconds=parse_seconds)
        (directory / "metrics.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True, help="normalized input CSV")
    parser.add_argument("--out", type=Path, required=True, help="parent of python/ and sqlite/")
    args = parser.parse_args()
    try:
        run(args.events, args.out)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
