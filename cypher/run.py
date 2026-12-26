"""Load event-level relationships and export unique, ordered two-hop pairs."""

import argparse
import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path
from time import perf_counter

from data import HEADER, read_events

# Pair identity is independent of the intermediary and the witnessing event IDs.
_PATH = """MATCH (a:User)-[x:MESSAGE]->(b:User)-[y:MESSAGE]->(c:User)
WHERE a <> b AND b <> c AND a <> c"""
MATCHES = {
    "static": _PATH,
    "strict": _PATH + " AND x.ts < y.ts",
    "day": _PATH + " AND x.ts < y.ts AND y.ts - x.ts <= 86400",
}
QUERIES = {
    name: match + "\nRETURN DISTINCT a.id AS src, c.id AS dst ORDER BY src, dst"
    for name, match in MATCHES.items()
}
COUNT_QUERIES = {
    name: match + "\nWITH DISTINCT a.id AS src, c.id AS dst\nRETURN count(*) AS pairs"
    for name, match in MATCHES.items()
}


def connect():
    """Use only the loopback Bolt port bound by compose.neo4j.yaml."""
    password = os.environ.get("NEO4J_PASSWORD")
    if not password:
        raise ValueError("Set the temporary NEO4J_PASSWORD used by Docker Compose")
    from neo4j import GraphDatabase

    port = int(os.environ.get("TGL_BOLT_PORT", "17687"))
    return GraphDatabase.driver(
        f"bolt://127.0.0.1:{port}", auth=("neo4j", password), telemetry_disabled=True
    )


def load(session, path: Path) -> dict:
    """Import atomically on an empty graph. Accept a repeat only on exact agreement.

    This lab assumes a single writer. Other relationship types, e.g. materialized
    summaries, are invisible to the reference queries and left untouched.
    """
    events = read_events(path)
    users = sorted({user for _, src, dst, _ in events for user in (src, dst)})
    empty = session.run("MATCH (n) RETURN count(n) = 0").single(strict=True)[0]
    if empty:
        session.run(
            "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE"
        ).consume()
        session.run(
            "CREATE CONSTRAINT event_id IF NOT EXISTS FOR ()-[m:MESSAGE]-() "
            "REQUIRE m.event_id IS UNIQUE"
        ).consume()

    with session.begin_transaction() as tx:
        if empty:
            tx.run("UNWIND $ids AS id CREATE (:User {id: id})", ids=users).consume()
            # CREATE preserves repeated (src, dst, ts) tuples with different IDs.
            tx.run(
                """
                UNWIND $events AS e
                MATCH (a:User {id: e.src}), (b:User {id: e.dst})
                CREATE (a)-[:MESSAGE {event_id: e.event_id, ts: e.ts}]->(b)
                """,
                events=[dict(zip(HEADER, event)) for event in events],
            ).consume()

        actual_users = [row[0] for row in tx.run("MATCH (u:User) RETURN u.id ORDER BY u.id")]
        actual_events = tx.run(
            "MATCH (a)-[m:MESSAGE]->(b) "
            "RETURN m.event_id, a.id, b.id, m.ts, a:User AND b:User"
        )
        remaining = set(events)
        for event_id, src, dst, ts, labeled in actual_events:
            event = (event_id, src, dst, ts)
            if not labeled or event not in remaining:
                raise ValueError("Unexpected MESSAGE in Neo4j. Use a fresh lab instance.")
            remaining.remove(event)
        if remaining or actual_users != users:
            raise ValueError("Neo4j graph differs from the CSV. Use a fresh lab instance.")
        tx.commit()
    return {"events": len(events), "users": len(users), "reused": not empty}


def compact_profile(node: dict) -> dict:
    """Keep operator statistics without Bolt metadata or query parameters."""
    args = node["args"]
    profile = {
        "operator": node["operatorType"].split("@")[0],
        "rows": node["rows"],
        "db_hits": node["dbHits"],
        "children": [compact_profile(child) for child in node.get("children", [])],
    }
    for key, field in (
        ("Memory", "memory_bytes"),
        ("GlobalMemory", "global_memory_bytes"),
        ("EstimatedRows", "estimated_rows"),
        ("runtime", "runtime"),
        ("planner", "planner"),
    ):
        if key in args:
            profile[field] = args[key]
    return profile


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def export(session, name: str, directory: Path, profile: bool) -> dict:
    """Time the end-to-end export separately from the server-side count profile."""
    from neo4j import Query

    start = perf_counter()
    pairs = 0
    with (directory / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("src", "dst"))
        for row in session.run(Query(QUERIES[name], timeout=120)):
            writer.writerow(row)
            pairs += 1
    elapsed = perf_counter() - start
    if profile:
        result = session.run(Query("PROFILE " + COUNT_QUERIES[name], timeout=120))
        if result.single(strict=True)["pairs"] != pairs:
            raise ValueError(f"{name}: profile count disagrees with exported rows")
        plan = compact_profile(result.consume().profile)
        _write_json(directory / f"profile-{name}.json", plan)
    return {"pairs": pairs, "export_seconds": elapsed}


def run(events: Path, out: Path, *, profile: bool = True) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with connect() as driver, driver.session(database="neo4j") as session:
        metrics = {
            "server": driver.get_server_info().agent,
            "events_sha256": hashlib.sha256(events.read_bytes()).hexdigest(),
            "profiled_counts": profile,
        }
        start = perf_counter()
        metrics["graph"] = load(session, events)
        metrics["load_and_check_seconds"] = perf_counter() - start
        # A failed export must never publish a mixture of old and new results.
        with tempfile.TemporaryDirectory(dir=out) as temporary:
            stage = Path(temporary)
            metrics["variants"] = {
                name: export(session, name, stage, profile) for name in QUERIES
            }
            _write_json(stage / "metrics.json", metrics)
            target = out / "neo4j"
            target.mkdir(exist_ok=True)
            for name in QUERIES:
                for file in (f"{name}.csv", f"profile-{name}.json"):
                    if (stage / file).exists():
                        (stage / file).replace(target / file)
                    else:
                        (target / file).unlink(missing_ok=True)
            (stage / "metrics.json").replace(target / "metrics.json")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skip-profile", action="store_true", help="only export pairs")
    args = parser.parse_args()
    try:
        metrics = run(args.events, args.out, profile=not args.skip_profile)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
