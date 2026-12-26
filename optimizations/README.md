# Edge extrema

For fixed, distinct users A, B and C, let X and Y be the nonempty sets of
times on A → B and B → C. A strictly ordered path exists exactly when
`min(X) < max(Y)`. Every witness x < y implies min(X) ≤ x < y ≤ max(Y).
Conversely, those extrema are timestamps of actual events. Evaluate the
predicate **per intermediary** before deduplicating (A, C).

This proof establishes existence. A summary loses multiplicities of valid
paths and cannot answer a bounded-wait query in general. For example, take
Y = {100001} and either of the following first legs in seconds.

| X | Minimum positive wait | Strict | Within 24 h |
| --- | ---: | --- | --- |
| 0, 100000, 200000 | 1 | Yes | Yes |
| 0, 5000, 200000 | 95001 | Yes | No |

Both first legs have identical minimum, maximum and count. Both engines
evaluate this counterexample at verification time. The same two histories
also appear in the hand-checked fixture for users 19–24.

## Reproduce

Use the repository's isolated local services. Set `POSTGRES_PASSWORD` and
`NEO4J_PASSWORD` in the environment. The default loopback ports are 15432
and 17687, configurable through `TGL_PG_PORT` and `TGL_BOLT_PORT`.

Run from the repository root with normalized events and experiment 01's
Python reference exports. Substitute the corresponding paths if needed.
Keep the output root separate from experiment 01.

```sh
set -e
events=.artifacts/events.csv
reference=.artifacts/01/python
out=.artifacts/02
python -m unittest optimizations.test_extrema
for engine in postgres neo4j; do
    python -m optimizations.run --events "$events" --out "$out" --engine "$engine"
    python -m bench.compare --expected "$reference" --actual "$out/$engine" --variants strict day
    python -m bench.compare --expected "$reference/strict.csv" --actual "$out/$engine/extrema.csv"
done
for engine in neo4j postgres; do
    python -m optimizations.benchmark --events "$events" --out "$out" --engine "$engine"
done
```

The PostgreSQL adapter uses temporary tables scoped to one connection and
includes statistics collection in the build. Neo4j reuses the event graph
only when it matches the input. It creates a separate set of `EXTREMA`
relationships tagged with a per-run ID and removes that set on exit.
Use a fresh disposable Neo4j instance to switch inputs or after a hard crash.
Run one writer at a time.

## Interpret the outputs

- `verification.json` records the event digest, summary cardinality, boundary
  cases and a streaming symmetric difference of sorted raw and optimized
  strict pairs. The day variant always uses raw events. Verification times
  include fetch, ordering and CSV writing in the export step.
- `benchmark.json` records the engine version, setup times, two warmup rounds,
  ten measured rounds, median and unscaled median absolute deviation in seconds.
  Each round reverses the order of the two queries relative to the preceding
  round in that phase. Timings cover one client round trip for a server-side
  count of distinct pairs. Any wrong count aborts the run. Only use results
  with `complete` set to true.
- `witnesses` counts valid combinations **before** endpoint deduplication.
  The units are event pairs for strict and directed link pairs for extrema.
  The counts and `*.plan.json` profiles are collected after the timed rounds.
- Compare variants within one engine. Both representations coexist.
  Neo4j checks the run ID on summary relationships. PostgreSQL uses default
  memory settings and disables automatic statement preparation. Plans can
  reveal temporary disk use. The rebuild timing covers one full rebuild,
  with incremental maintenance and cold caches outside this experiment.
