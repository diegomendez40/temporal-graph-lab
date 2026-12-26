"""Measure the information left in per-link timestamp extrema for a 24h wait."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from bench.compare import read_pairs
from data import read_events


def bounds(events, limit=86_400):
    """Compute sufficient and necessary tests using only the two actual endpoints."""
    links = defaultdict(dict)
    for _, a, b, t in events:
        if a != b:
            first, last = links[a].get(b, (t, t))
            links[a][b] = min(first, t), max(last, t)

    widest, witnessed, candidates = set(), set(), set()
    for a, first_legs in links.items():
        for b, x in first_legs.items():
            for c, y in links.get(b, {}).items():
                if a == c or y[1] <= x[0] or y[0] - x[1] > limit:
                    continue
                # A feasible delay could exist if the time ranges were continuous.
                candidates.add((a, c))
                if y[1] - x[0] <= limit:
                    widest.add((a, c))
                if any(0 < t2 - t1 <= limit for t1 in x for t2 in y):
                    witnessed.add((a, c))
    return widest, witnessed, candidates


def diagnose(events, actual):
    widest, witnessed, candidates = bounds(events)
    if not widest <= witnessed <= actual <= candidates:
        raise ValueError("the observed day result violates the extrema bounds")
    return {
        "earliest_to_latest": len(widest),
        "any_extreme_witness": len(witnessed),
        "day": len(actual),
        "interval_candidates": len(candidates),
        "needs_further_check": len(candidates - witnessed),
        "true_inside_gap": len(actual - witnessed),
        "false_inside_gap": len(candidates - actual),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--day", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(diagnose(read_events(args.events), set(read_pairs(args.day))), indent=2))
