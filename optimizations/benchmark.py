"""Measure server-side strict pair counts after verifying the exported pair sets."""

import json
from statistics import median
from time import perf_counter

from optimizations.run import arguments, connect, digest, prepare


def schedule(warmups, repeats):
    """Balance first/second position across each pair of successive rounds."""
    variants = ("strict", "extrema")
    for phase, rounds in (("warmup", warmups), ("measure", repeats)):
        for i in range(rounds):
            for variant in variants if i % 2 == 0 else reversed(variants):
                yield phase, i + 1, variant


def verified_input(events, directory):
    proof = json.loads((directory / "verification.json").read_text(encoding="utf-8"))
    if digest(events) != proof["events_sha256"] or not proof["comparison"]["equal"]:
        raise ValueError("the event input or pair comparison was not verified")
    for variant in ("strict", "extrema"):
        if digest(directory / f"{variant}.csv") != proof[variant]["sha256"]:
            raise ValueError(f"{variant}.csv changed after verification")
    return proof


def summarize(samples, variant):
    times = [
        row["seconds"] for row in samples
        if row["phase"] == "measure" and row["variant"] == variant
    ]
    middle = median(times)
    return {
        "median_seconds": middle,
        "mad_seconds": median(abs(value - middle) for value in times),
    }


def benchmark(events, out, engine, warmups=2, repeats=10):
    if warmups < 0 or repeats < 1:
        raise ValueError("use nonnegative warmups and positive repeats")
    folder = out / engine
    proof = verified_input(events, folder)
    outfile = folder / "benchmark.json"
    stats = {
        "engine": engine,
        "events_sha256": proof["events_sha256"],
        "pairs": proof["strict"]["pairs"],
        "warmups_per_variant": warmups,
        "repeats_per_variant": repeats,
        "samples": [],
        "complete": False,
    }
    try:
        with connect(engine) as db:
            stats.update(prepare(db, events))
            for key in ("events", "links", "version"):
                if stats[key] != proof[key]:
                    raise ValueError(f"{key} changed since verification")
            for phase, index, variant in schedule(warmups, repeats):
                start = perf_counter()
                count = db.count(variant)
                elapsed = perf_counter() - start
                stats["samples"].append({
                    "phase": phase, "round": index, "variant": variant,
                    "seconds": elapsed, "pairs": count,
                })
                if count != stats["pairs"]:
                    raise ValueError(f"{variant} returned {count} pairs, expected {stats['pairs']}")
            # Do not let instrumentation or witness enumeration warm up the timed queries.
            for variant in ("strict", "extrema"):
                stats[variant] = summarize(stats["samples"], variant)
                stats[variant]["witnesses"] = db.witnesses(variant)
                plan = db.profile(variant)
                (folder / f"{variant}.plan.json").write_text(
                    json.dumps(plan, indent=2) + "\n", encoding="utf-8"
                )
        stats["complete"] = True
    except Exception as exc:
        # Keep partial samples, without exporting driver errors that might contain credentials.
        stats["error_type"] = type(exc).__name__
        raise
    finally:
        outfile.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(outfile)


if __name__ == "__main__":
    parser = arguments(__doc__)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    benchmark(args.events, args.out, args.engine, args.warmups, args.repeats)
