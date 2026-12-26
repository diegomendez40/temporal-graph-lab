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

From the repository root, activate the Python 3.12 environment from
[experiment 01](../README.md#reproduce) and install the PostgreSQL driver.
The integration target uses the small manual fixture. Either full target
loads CollegeMsg and compares all three exports for each engine against
the Python reference. The benchmark includes that check before timing.

```sh
python -m pip install -r requirements-extrema.txt
make extrema-integration
make extrema-verify
make extrema-benchmark
```

All commands run Neo4j and PostgreSQL in turn in disposable Compose
projects. They generate passwords locally. The default loopback ports
are 17687 and 15432, configurable with `TGL_BOLT_PORT` and `TGL_PG_PORT`.
Run one command per checkout at a time. Find results under
`.artifacts/extrema-<mode>/<engine>/` and the bounded-wait analysis in
`.artifacts/extrema-<mode>/bounds.json`. A successful run writes
`success.json` in the output root after both containers have been removed.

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
