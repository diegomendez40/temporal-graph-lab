"""Compare DuckDB and Cypher at four UTC timestamp resolutions."""

import argparse
import csv
import hashlib
import json
import platform
from pathlib import Path

import duckdb
import neo4j

from bench.compare import compare_files, read_pairs
from bench.lab import CACHE, checked_run, database, run
from cypher.run import connect, load
from data import read_events
from data.prepare import prepare
from reference.run import run_python

HERE = Path(__file__).parent
WIDTHS = (1, 60, 3600, 86400)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(rows, directory, width, static):
    """Align the complete membership table with Python, including rejected pairs."""
    directory.mkdir(exist_ok=True)
    with (directory / f"strict-{width}.csv").open("w", newline="") as s, (
        directory / f"ties-{width}.csv"
    ).open("w", newline="") as t:
        strict, ties = (csv.writer(f, lineterminator="\n") for f in (s, t))
        strict.writerow(("src", "dst"))
        ties.writerow(("src", "dst"))
        for pair, (src, dst, earlier, allowed) in zip(read_pairs(static), rows, strict=True):
            if (src, dst) != pair:
                raise ValueError(f"{directory.name} at {width}s disagrees with static pairs")
            if earlier:
                strict.writerow(pair)
            if allowed:
                ties.writerow(pair)


def duckdb_pairs(events, out):
    with duckdb.connect(config={"threads": 2}) as db:
        db.execute(
            """CREATE TEMP TABLE events AS SELECT * FROM read_csv(?, header=true,
               columns={'event_id':'BIGINT','src':'BIGINT','dst':'BIGINT','ts':'BIGINT'})""",
            [str(events)],
        )
        db.execute((HERE / "membership.sql").read_text())
        for w in WIDTHS:
            rows = db.execute(
                """SELECT src, dst, strict_ok, ties_ok FROM membership
                   WHERE w = ? ORDER BY src, dst""",
                [w],
            ).fetchall()
            export(rows, out / "duckdb", w, out / "python/static.csv")
        result = db.execute((HERE / "changes.sql").read_text())
        fields = [column[0] for column in result.description]
        return [dict(zip(fields, row, strict=True)) for row in result.fetchall()]


def neo4j_pairs(events, out):
    query = neo4j.Query((HERE / "membership.cypher").read_text(), timeout=120)
    with database("graph", "compose.neo4j.yaml", "NEO4J_PASSWORD"):
        with connect() as driver, driver.session(database="neo4j") as session:
            graph = load(session, events)
            for w in WIDTHS:
                export(session.run(query, w=w), out / "neo4j", w, out / "python/static.csv")
            return graph, driver.get_server_info().agent


def validate_changes(rows, out):
    """Check SQL against the exported sets, including the direction of each change."""
    if [r["seconds"] for r in rows] != list(WIDTHS):
        raise ValueError("Missing or unexpected resolution")
    static_count = sum(1 for _ in read_pairs(out / "python/static.csv"))
    reference = set(read_pairs(out / "python/strict.csv"))
    original = set(read_pairs(out / "duckdb/ties-1.csv"))
    previous_strict, previous_ties = reference, original
    for row in rows:
        w = row["seconds"]
        strict = set(read_pairs(out / f"duckdb/strict-{w}.csv"))
        ties = set(read_pairs(out / f"duckdb/ties-{w}.csv"))
        if not strict <= previous_strict <= reference <= original <= previous_ties <= ties:
            raise ValueError(f"Violates nested bucket inclusion at {w}s")
        expected = dict(
            seconds=w, static_pairs=static_count, strict_pairs=len(strict), ties_pairs=len(ties),
            strict_lost=len(reference - strict), strict_added=len(strict - reference),
            ties_lost=len(reference - ties), ties_added=len(ties - reference),
            original_ties=len(original - reference), added_by_rounding=len(ties - original),
        )
        if row != expected:
            raise ValueError(f"Inconsistent change counts at {w}s: {row} vs {expected}")
        previous_strict, previous_ties = strict, ties


def match(left, right):
    delta = compare_files(left, right)
    if not delta["equal"]:
        raise ValueError(f"{left} vs {right}: {delta}")
    return {
        "pairs": delta["actual"], "missing": delta["missing"],
        "extra": delta["extra"], "sha256": digest(left),
    }


def verify(out, rows):
    reference = match(out / "python/strict.csv", out / "duckdb/strict-1.csv")
    comparisons = {}
    for w in WIDTHS:
        for rule in ("strict", "ties"):
            name = f"{rule}-{w}.csv"
            comparisons[name] = match(out / "duckdb" / name, out / "neo4j" / name)
    validate_changes(rows, out)
    return {"python_strict": reference, "duckdb_vs_neo4j": comparisons}


def experiment(out, small):
    events = HERE / "examples.csv" if small else CACHE / "events.csv"
    if not small:
        prepare(CACHE / "CollegeMsg.txt.gz", events)
    records = read_events(events)
    if any(ts < 0 for _, _, _, ts in records):
        raise ValueError("UTC bucket arithmetic requires nonnegative Unix seconds")
    reference = out / "python"
    reference.mkdir(exist_ok=True)
    run_python(records, reference)
    if not small:
        for line in Path("reports/01/pairs.sha256").read_text().splitlines():
            expected, name = line.split()
            if digest(reference / name) != expected:
                raise ValueError(f"Experiment 01 digest mismatch for {name}")

    rows = duckdb_pairs(events, out)
    graph, server = neo4j_pairs(events, out)
    evidence = {
        "events_sha256": digest(events), "events": graph["events"], "users": graph["users"],
        "python": platform.python_version(), "duckdb": duckdb.__version__,
        "neo4j": server, "neo4j_driver": neo4j.__version__, **verify(out, rows),
    }
    with (out / "changes.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (out / "verification.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print((out / "changes.csv").read_text(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("integration", "verify"))
    args = parser.parse_args()
    with checked_run("resolution-" + args.mode) as output:
        run("unittest", "resolution.test_experiment")
        experiment(output, args.mode == "integration")
