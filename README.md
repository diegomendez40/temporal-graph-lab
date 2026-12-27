# Temporal Graph Lab

Alice wrote to Ben on Tuesday. Ben wrote to Cara on Monday. A static graph contains a two-hop path from Alice to Cara. Those particular messages occurred in the wrong order for the path to carry information.

This lab compares **ordered endpoint pairs**, not counts of walks. The same pair can have many witnesses. One valid witness is enough. All experiments use the directed, timestamped events in [CollegeMsg from Stanford SNAP](https://snap.stanford.edu/data/CollegeMsg.html).

## Experiment 01 · Which two-hop connections respect time?

For two events A → B at t₁ and B → C at t₂, require A, B and C to be distinct. A direct A → C edge does not disqualify the pair. Keep every input event, including repeated messages. Return each qualifying (A, C) once.

| Variant | Additional rule |
| --- | --- |
| `static` | None |
| `strict` | t₂ > t₁ |
| `day` | 1 ≤ t₂ − t₁ ≤ 86,400 seconds |

The clock has one-second resolution. Equal timestamps cannot establish strict order. A day here is an elapsed interval, independent of midnight or time zones. A feasible sequence says nothing about what anyone actually transmitted.

[Read the experiment report](reports/01.md) · [Inspect the hand-worked cases](tests/fixtures/README.md)

## Experiment 02 · When can we discard most timestamps?

A pair of extrema per directed link is sufficient for strict two-hop
reachability. Keeping both extrema and the event count still loses
information about bounded waits. Compare raw events with summaries in
PostgreSQL and Neo4j, including the cost of building the summaries.

[Proof, counterexample and commands](optimizations/README.md) · [Measured trade-offs](reports/02.md)

## Experiment 06 · What if only the date survives?

If two messages share a UTC day, requiring a later day can discard a real
sequence. Allowing a tie can also admit messages sent in reverse order.
On CollegeMsg these policies disagree on **20,456 endpoint pairs** at day
resolution. DuckDB and Neo4j agree on every pair at all four resolutions.

[Error curves, boundary cases and reproduction](reports/06.md) · [DuckDB query](resolution/membership.sql) · [Cypher query](resolution/membership.cypher)

## Reproduce

Use Python 3.12 and Make. Start with the small offline tests. They use only the standard library.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
make fixtures
```

For Neo4j, use Docker with Compose v2 or newer. The first run downloads the pinned Community image. Use a disposable local environment with a free loopback port (17687 by default, configurable via `TGL_BOLT_PORT`). Each command starts its own randomly named Compose project with a temporary password and removes its own containers and volumes on exit.

```sh
python -m pip install -r requirements.txt
make integration
make verify
make benchmark
```

- **integration** runs the hand-worked cases against Python, SQLite and Neo4j.
- **verify** fetches and checks the public archive, exports complete pairs from each implementation and compares them in both directions. The comparator rejects malformed rows, duplicates and incorrect numeric order.
- **benchmark** repeats verification on a fresh instance, then times three Neo4j count queries with two warm-ups and ten measured rounds. If you only need the full experiment, run this target directly.

Run one command at a time per checkout. Each run writes under `.artifacts/<target>/`. A successful run ends with `success.json`. Look for `sqlite.json` and `neo4j.json` for set differences. Inspect `<engine>/<variant>.csv` locally for the actual pairs. Output is sorted by numeric source then destination. IDs and timestamps are integers. The repository excludes the raw archive and full pair lists.

To work offline after installing dependencies and caching the image, place [CollegeMsg.txt.gz](https://snap.stanford.edu/data/CollegeMsg.txt.gz) in `.artifacts/`. The [loader](data/prepare.py) verifies the archive SHA-256, assigns a one-based event ID from the source line and checks the event and user counts before replacing the normalized CSV.

## Read the code

- [Independent Python traversal and SQLite self-join](reference/run.py)
- [Directed event relationships and Cypher queries](cypher/run.py)
- [Streaming comparison of sorted endpoint sets](bench/compare.py)
- [Experiment runner](bench/lab.py) and [count timing protocol](bench/counts.py)

## Data credit

Pietro Panzarasa, Tore Opsahl and Kathleen M. Carley (2009), *Patterns and dynamics of users' behavior and interaction: Network analysis of an online community*, Journal of the American Society for Information Science and Technology 60(5), 911–932. Temporal edge list distributed by [Stanford SNAP](https://snap.stanford.edu/data/CollegeMsg.html).
