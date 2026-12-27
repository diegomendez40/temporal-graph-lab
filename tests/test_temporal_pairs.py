"""Cross-check both reference engines against hand calculations and invariants."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reference.run import run


FIXTURES = Path(__file__).parent / "fixtures"
ENGINES = ("python", "sqlite")
VARIANTS = ("static", "strict", "day")


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as data:
        rows = csv.reader(data)
        next(rows)
        return [tuple(map(int, row)) for row in rows]


class TemporalPairsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_hand_calculated_outputs(self):
        run(FIXTURES / "events.csv", self.root)
        for engine in ENGINES:
            for variant in VARIANTS:
                with self.subTest(engine=engine, variant=variant):
                    self.assertEqual(
                        (self.root / engine / f"{variant}.csv").read_bytes(),
                        (FIXTURES / "expected" / f"{variant}.csv").read_bytes(),
                    )

    def assert_outputs(self, events, expected):
        path = self.root / "events.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("event_id", "src", "dst", "ts"))
            writer.writerows(events)
        run(path, self.root)
        for engine in ENGINES:
            for variant in VARIANTS:
                with self.subTest(engine=engine, variant=variant):
                    actual = read_csv(self.root / engine / f"{variant}.csv")
                    self.assertEqual(actual, expected[variant])

    def test_reversing_dates_keeps_only_the_static_path(self):
        pair = [(1, 3)]
        self.assert_outputs(
            [(1, 1, 2, 1), (2, 2, 3, 2)],
            {"static": pair, "strict": pair, "day": pair},
        )
        self.assert_outputs(
            [(1, 1, 2, 2), (2, 2, 3, 1)],
            {"static": pair, "strict": [], "day": []},
        )

    def test_event_order_duplicates_and_time_origin_are_irrelevant(self):
        events = read_csv(FIXTURES / "events.csv")
        shifted = [
            (i, src, dst, ts + 1_000_000_000)
            for i, (_, src, dst, ts) in enumerate(reversed(events * 2), start=1)
        ]
        expected = {
            v: read_csv(FIXTURES / "expected" / f"{v}.csv") for v in VARIANTS
        }
        self.assert_outputs(shifted, expected)

    def test_reversing_both_edges_and_time_transposes_each_result(self):
        events = read_csv(FIXTURES / "events.csv")
        horizon = max(ts for _, _, _, ts in events)
        mirrored = [(i, dst, src, horizon - ts) for i, src, dst, ts in events]
        expected = {
            v: sorted((c, a) for a, c in read_csv(FIXTURES / "expected" / f"{v}.csv"))
            for v in VARIANTS
        }
        self.assert_outputs(mirrored, expected)
