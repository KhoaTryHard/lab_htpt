import asyncio
import unittest

from dht_lab.benchmark import percentile, run


class BenchmarkTests(unittest.TestCase):
    def test_nearest_rank_on_small_sample(self):
        self.assertEqual(percentile(list(range(1, 12)), 0.95), 11)

    def test_invalid_sample_count(self):
        with self.assertRaises(ValueError):
            asyncio.run(run(4, 0, 32))
