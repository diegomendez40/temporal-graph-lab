"""Warm two-hop counts, run only after checking all three complete pair sets."""

import argparse
import csv
import time
from pathlib import Path

from neo4j import Query

from cypher.run import COUNT_QUERIES, connect


def benchmark(output):
    expected = {}
    for variant in COUNT_QUERIES:
        with (output / "python" / f"{variant}.csv").open() as stream:
            expected[variant] = sum(1 for _ in stream) - 1
    with (
        connect() as driver,
        driver.session(database="neo4j") as session,
        (output / "counts.csv").open("w", encoding="utf-8", newline="") as file,
    ):
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["phase", "round", "variant", "pairs", "client_ms"])
        # Rotate the three variants through each position to avoid fixed order effects.
        variants = list(COUNT_QUERIES)
        for i in range(12):
            phase, number = ("warmup", i + 1) if i < 2 else ("sample", i - 1)
            for name in variants:
                query = Query(COUNT_QUERIES[name], timeout=120)
                start = time.perf_counter_ns()
                pairs = session.run(query).single(strict=True)["pairs"]
                elapsed = (time.perf_counter_ns() - start) / 1e6
                if pairs != expected[name]:
                    raise ValueError(f"{name}: got {pairs} pairs, expected {expected[name]}")
                writer.writerow([phase, number, name, pairs, f"{elapsed:.3f}"])
                file.flush()
            variants.append(variants.pop(0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    benchmark(parser.parse_args().out)
