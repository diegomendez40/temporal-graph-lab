"""Small, hand-computed cases for each bucket boundary and policy."""

import tempfile
import unittest
from pathlib import Path

from bench.compare import read_pairs
from data import read_events
from reference.run import run_python
from resolution.experiment import HERE, WIDTHS, duckdb_pairs, export, match, validate_changes


# Each pair maps to the largest width still strictly ordered (0 if none)
# and the smallest width allowing a tie or strict order (None if never).
CASES = {
    (1, 3): (0, 1),             # equal timestamps
    (4, 6): (1, 1),             # 10 -> 11
    (7, 9): (0, 60),            # 11 -> 10
    (10, 12): (60, 1),          # 59 -> 60
    (13, 15): (3600, 1),        # 3599 -> 3600
    (16, 18): (86400, 1),       # 86399 -> 86400
    (19, 21): (86400, 1),       # delay exceeds a day
    (22, 24): (86400, 1),       # two intermediaries, duplicate event and direct edge
    (28, 30): (0, None),        # reverse order across UTC midnight
    (31, 33): (0, 60),          # neither intermediary witnesses strict order
    (35, 37): (0, 3600),        # 60 -> 59
    (38, 40): (0, 86400),       # 3600 -> 3599
}


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        (self.out / "python").mkdir()
        events = HERE / "examples.csv"
        run_python(read_events(events), self.out / "python")
        self.rows = duckdb_pairs(events, self.out)

    def test_exact_membership(self):
        # The two-node cycle and loops on 26 and 27 must contribute no pairs.
        self.assertEqual(list(read_pairs(self.out / "python/static.csv")), sorted(CASES))
        for w in WIDTHS:
            strict = [p for p, (last, _) in CASES.items() if w <= last]
            ties = [p for p, (_, first) in CASES.items() if first and first <= w]
            for rule, expected in (("strict", strict), ("ties", ties)):
                with self.subTest(width=w, rule=rule):
                    path = self.out / f"duckdb/{rule}-{w}.csv"
                    self.assertEqual(list(read_pairs(path)), sorted(expected))
        validate_changes(self.rows, self.out)

    def test_input_order_and_duplicate_do_not_change_membership(self):
        header, *events = (HERE / "examples.csv").read_text().splitlines()
        # Remove event 19, an exact repeat of event 17, and reverse file order.
        path = self.out / "reversed.csv"
        path.write_text(header + "\n" + "".join(
            row + "\n" for row in reversed(events) if not row.startswith("19,")
        ))
        before = {p: p.read_bytes() for p in (self.out / "duckdb").glob("*.csv")}
        self.assertEqual(duckdb_pairs(path, self.out), self.rows)
        for file, contents in before.items():
            self.assertEqual(file.read_bytes(), contents)

    def test_swapped_pair_with_unchanged_count(self):
        source = self.out / "duckdb/strict-60.csv"
        altered = self.out / "other.csv"
        altered.write_text(source.read_text().replace("10,12", "7,9"))
        with self.assertRaisesRegex(ValueError, "missing.*1.*extra.*1"):
            match(source, altered)

    def test_inclusion_uses_pair_identity(self):
        path = self.out / "duckdb/strict-60.csv"
        path.write_text(path.read_text().replace("10,12", "7,9"))
        with self.assertRaisesRegex(ValueError, "nested bucket"):
            validate_changes(self.rows, self.out)

    def test_static_check_includes_pairs_rejected_under_both_rules(self):
        static = self.out / "python/static.csv"
        # Dropping (28, 30) would leave both output files' counts unchanged.
        rows = [
            (a, c, last == 86400, first is not None)
            for (a, c), (last, first) in CASES.items() if (a, c) != (28, 30)
        ]
        with self.assertRaisesRegex(ValueError, "static pairs"):
            export(rows, self.out / "incomplete", 86400, static)

    def test_distinguish_original_ties_from_rounding(self):
        self.rows[1]["added_by_rounding"] = self.rows[1]["ties_added"]
        with self.assertRaisesRegex(ValueError, "Inconsistent change"):
            validate_changes(self.rows, self.out)
