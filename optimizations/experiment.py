"""Compare complete sets before timing the two strict-order strategies."""

import argparse

from bench.lab import check, checked_run, database, run, sources

SERVICES = {
    "neo4j": ("graph", "compose.neo4j.yaml", "NEO4J_PASSWORD"),
    "postgres": ("pg", "compose.postgres.yaml", "POSTGRES_PASSWORD"),
}


def experiment(mode, output):
    small = mode == "integration"
    run("unittest", "discover", "-s", "optimizations")
    events = sources(output, small)
    reference = output / "python"
    with (output / "bounds.json").open("w") as stream:
        run("optimizations.bounds", "--events", events, "--day", reference / "day.csv",
            stdout=stream)
    for engine, service in SERVICES.items():
        args = ("--events", events, "--out", output, "--engine", engine)
        folder = output / engine
        with database(*service):
            run("optimizations.run", *args)
            check(reference, folder, folder / "raw.json", "--variants", "strict", "day")
            check(reference / "strict.csv", folder / "extrema.csv", folder / "summary.json")
            if mode == "benchmark":
                run("optimizations.benchmark", *args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("integration", "verify", "benchmark"))
    mode = parser.parse_args().mode
    with checked_run(f"extrema-{mode}") as output:
        experiment(mode, output)
