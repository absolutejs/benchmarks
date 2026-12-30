import json
from pathlib import Path
import unittest

from route_pairs import BUILDS, DURATION, ORDERS, schedule, summary


class RouteTests(unittest.TestCase):
    def test_balanced(self):
        for case in DURATION:
            orders = [tuple(k for r,c,k in schedule() if c == case and r == i)
                      for i in range(len(ORDERS))]
            self.assertEqual(len(set(orders)), 6)
            for position in zip(*orders, strict=True):
                for build in BUILDS:
                    self.assertEqual(position.count(build), 2)

    def test_data(self):
        data = json.loads((Path(__file__).parent/"results/route-pairs.json").read_text())
        self.assertEqual(len(list(summary(data))), 16)
        data["rows"].pop()
        with self.assertRaises(ValueError):
            list(summary(data))
