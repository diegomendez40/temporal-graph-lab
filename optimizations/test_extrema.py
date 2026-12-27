"""Offline regression tests. The two live engines also run these inputs via the 01 fixture."""

import itertools
import sqlite3
import tempfile
import unittest
from contextlib import closing
from importlib.resources import files
from pathlib import Path

from data import read_events
from optimizations.benchmark import schedule, summarize
from optimizations.postgres import select_pairs
from optimizations.run import export

FIXTURE = files("tests") / "fixtures"


class ExtremaTests(unittest.TestCase):
    def test_strict_equivalence_including_ties_and_repetitions(self):
        sequences = [
            times for size in (1, 2, 3)
            for times in itertools.combinations_with_replacement([0, 1, 86_400, 86_401], size)
        ]
        for first, second in itertools.product(sequences, repeat=2):
            expected = any(x < y for x in first for y in second)
            self.assertEqual(expected, min(first) < max(second), (first, second))

    def test_same_summaries_different_bounded_waits(self):
        a, b = [0, 100_000, 200_000], [0, 5_000, 200_000]

        def summary(times):
            return min(times), max(times), len(times)

        self.assertEqual(summary(a), summary(b))
        waits = [min(100_001 - x for x in times if x < 100_001) for times in (a, b)]
        self.assertEqual(waits, [1, 95_001])

    def test_sql_projection_against_handwritten_cases(self):
        # The portable SELECTs also run under SQLite, using an attached in-memory schema.
        with closing(sqlite3.connect(":memory:")) as db, tempfile.TemporaryDirectory() as tmp:
            db.execute("ATTACH ':memory:' AS pg_temp")
            db.execute("CREATE TABLE pg_temp.events (id, src, dst, ts)")
            db.executemany("INSERT INTO pg_temp.events VALUES (?, ?, ?, ?)",
                           read_events(FIXTURE / "events.csv"))
            db.execute("""
                CREATE TABLE pg_temp.links AS
                SELECT src, dst, min(ts) AS first_ts, max(ts) AS last_ts
                FROM pg_temp.events GROUP BY src, dst
            """)
            for variant in ("strict", "day", "extrema"):
                with self.subTest(variant=variant):
                    expected = "strict" if variant == "extrema" else variant
                    sql = select_pairs(variant) + " ORDER BY x.src, y.dst"
                    target = Path(tmp) / "pairs.csv"
                    export(target, db.execute(sql))
                    reference = FIXTURE / "expected" / f"{expected}.csv"
                    self.assertEqual(target.read_bytes(), reference.read_bytes())

    def test_duplicate_or_unordered_exports_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            for pair in [(1, 3), (1, 2), (9, 9)]:
                with self.assertRaises(ValueError):
                    export(Path(tmp) / "out.csv", [(1, 3), pair])


class BenchmarkTests(unittest.TestCase):
    def test_balanced_repetitions(self):
        runs = list(schedule(2, 10))
        self.assertEqual(len(runs), 24)
        self.assertEqual(runs[:2], [("warmup", 1, "strict"), ("warmup", 1, "extrema")])
        self.assertEqual(runs[4:8], [
            ("measure", 1, "strict"), ("measure", 1, "extrema"),
            ("measure", 2, "extrema"), ("measure", 2, "strict"),
        ])
        for variant in ("strict", "extrema"):
            self.assertEqual(sum(name == variant for _, _, name in runs[4::2]), 5)

    def test_warmups_excluded_from_median_and_mad(self):
        samples = [
            {"phase": phase, "variant": variant, "seconds": seconds}
            for (phase, _, variant), seconds in zip(schedule(1, 3), (99, 99, 4, 9, 10, 5, 1, 7))
        ]
        self.assertEqual(summarize(samples, "strict"), {"median_seconds": 4, "mad_seconds": 1})
        self.assertEqual(summarize(samples, "extrema"), {"median_seconds": 9, "mad_seconds": 1})
