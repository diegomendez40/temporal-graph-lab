import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.compare import SAMPLE_LIMIT, VARIANTS, compare_files


FIXTURES = Path(__file__).parent / "fixtures" / "expected"


class PairComparisonTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.expected = Path(temp.name) / "expected.csv"
        self.actual = Path(temp.name) / "actual.csv"
        self.expected.write_bytes(b"src,dst\n2,3\n2,10\n10,1\n")

    def cli(self, expected, actual, *options):
        result = subprocess.run(
            [sys.executable, "-m", "bench.compare", "--expected", expected,
             "--actual", actual, *options],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.stderr, "")
        return result.returncode, json.loads(result.stdout)

    def test_numeric_pair_order(self):
        self.actual.write_bytes(self.expected.read_bytes())
        result = compare_files(self.expected, self.actual)
        self.assertTrue(result["equal"])
        self.assertEqual(result["expected"], 3)
        self.assertEqual(result["actual"], 3)

    def test_same_size_different_pairs(self):
        self.actual.write_bytes(b"src,dst\n2,3\n3,2\n10,1\n")
        status, report = self.cli(self.expected, self.actual)
        self.assertEqual(status, 1)
        self.assertFalse(report["equal"])
        result = report["results"]["file"]
        self.assertEqual(result["expected"], result["actual"])
        self.assertEqual((result["missing"], result["extra"]), (1, 1))
        self.assertEqual(result["missing_sample"], [[2, 10]])
        self.assertEqual(result["extra_sample"], [[3, 2]])

    def test_empty_and_unmatched_tails(self):
        self.actual.write_bytes(b"src,dst\n")
        self.assertTrue(compare_files(self.actual, self.actual)["equal"])
        self.assertEqual(compare_files(self.expected, self.actual)["missing"], 3)
        self.assertEqual(compare_files(self.actual, self.expected)["extra"], 3)
        self.actual.write_bytes(self.expected.read_bytes() + b"11,1\n12,1\n13,1\n14,1\n")
        result = compare_files(self.expected, self.actual)
        self.assertEqual(result["extra"], 4)
        self.assertEqual(len(result["extra_sample"]), SAMPLE_LIMIT)

    def test_both_inputs_must_follow_the_contract(self):
        for bad in (
            b"", b"dst,src\n2,3\n", b"src,dst\r\n2,3\r\n", b"src,dst\n1,2\r\n",
            b"src,dst\n2,3\n2,3\n", b"src,dst\n2,10\n2,3\n", b"src,dst\n2,2\n",
            b"src,dst\n2,3", b"src,dst\n2,3,4\n", b"src,dst\n2,x\n", b"src,dst\n\n",
        ):
            with self.subTest(bad=bad):
                self.actual.write_bytes(bad)
                with self.assertRaises(ValueError):
                    compare_files(self.expected, self.actual)
                with self.assertRaises(ValueError):
                    compare_files(self.actual, self.expected)

    def test_invalid_export_is_an_error_even_after_a_difference(self):
        self.actual.write_bytes(b"src,dst\n1,2\n1,2\n")
        status, report = self.cli(self.expected, self.actual)
        self.assertEqual(status, 2)
        self.assertIn("duplicate pair", report["error"])

    def test_directory_and_subset(self):
        status, report = self.cli(FIXTURES, FIXTURES)
        self.assertEqual(status, 0)
        self.assertEqual(tuple(report["results"]), VARIANTS)
        partial = self.actual.parent
        for name in ("strict.csv", "day.csv"):
            (partial / name).write_bytes((FIXTURES / name).read_bytes())
        status, report = self.cli(FIXTURES, partial, "--variants", "strict", "day")
        self.assertEqual(status, 0)
        self.assertEqual(tuple(report["results"]), ("strict", "day"))
        status, report = self.cli(FIXTURES, partial)
        self.assertEqual(status, 2)
        self.assertIn("static.csv", report["error"])
