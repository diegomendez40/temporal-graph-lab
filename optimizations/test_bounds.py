import unittest
from itertools import product
from random import Random

from optimizations.bounds import bounds


class BoundsTests(unittest.TestCase):
    def test_equal_extrema_can_hide_opposite_answers(self):
        for interior in (5_000, 100_000):
            first = [(i, 1, 2, t) for i, t in enumerate((0, interior, 200_000))]
            self.assertEqual(bounds(first + [(3, 2, 3, 100_001)]), (set(), set(), {(1, 3)}))

    def test_bounds_hold_under_duplicates_and_multiple_intermediaries(self):
        rng = Random(31)
        for _ in range(100):
            events = [(i, rng.randrange(5), rng.randrange(5), rng.randrange(8)) for i in range(20)]
            exact = {
                (a, c) for (_, a, b, t1), (_, d, c, t2) in product(events, repeat=2)
                if b == d and len({a, b, c}) == 3 and 0 < t2 - t1 <= 2
            }
            low, proven, high = bounds(events, limit=2)
            self.assertTrue(low <= proven <= exact <= high)
