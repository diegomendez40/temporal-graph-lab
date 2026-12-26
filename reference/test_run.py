import json
import tempfile
import unittest
from pathlib import Path

from reference.run import run


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.events = self.root / "events.csv"

    def check_results(self, rows, expected):
        self.events.write_text("event_id,src,dst,ts\n" + rows, encoding="utf-8")
        run(self.events, self.root)
        for engine in ("python", "sqlite"):
            folder = self.root / engine
            metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
            for variant, pairs in expected.items():
                with self.subTest(engine=engine, variant=variant):
                    self.assertEqual(
                        (folder / f"{variant}.csv").read_bytes(),
                        ("src,dst\n" + pairs).encode(),
                    )
                    self.assertEqual(metrics[variant]["pairs"], len(pairs.splitlines()))
                    if engine == "sqlite":
                        self.assertTrue((folder / f"{variant}.plan.txt").stat().st_size)
                        self.assertTrue((folder / f"{variant}.sql").stat().st_size)

    def test_numeric_order_ties_and_window_bounds(self):
        self.check_results(
            "1,10,11,0\n2,11,12,86400\n"
            "3,2,3,7\n4,3,4,8\n"
            "5,5,6,2\n6,6,7,86403\n"
            "7,20,21,3\n8,21,22,3\n",
            {
                "static": "2,4\n5,7\n10,12\n20,22\n",
                "strict": "2,4\n5,7\n10,12\n",
                "day": "2,4\n10,12\n",
            },
        )

    def test_rows_may_be_out_of_order_or_repeated(self):
        # The direct edge, duplicate event and alternative intermediary all coexist.
        rows = "1,2,3,10\n2,1,2,8\n3,1,2,8\n4,1,3,1\n5,1,4,9\n6,4,3,10\n"
        self.check_results(rows, dict.fromkeys(("static", "strict", "day"), "1,3\n"))

    def test_empty_input_or_fewer_than_three_distinct_users(self):
        for rows in ("", "1,1,1,0\n2,1,2,1\n3,2,1,2\n4,2,2,3\n"):
            with self.subTest(rows=rows):
                self.check_results(rows, dict.fromkeys(("static", "strict", "day"), ""))
