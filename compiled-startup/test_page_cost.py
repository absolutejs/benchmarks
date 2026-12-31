import json
from pathlib import Path
import unittest

from page_cost_stats import summarize


class PageCost(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("results").joinpath("page-cost.json").read_text())

    def test_report(self):
        rows = list(summarize(self.data))
        self.assertEqual(len(rows), 42)
        self.assertEqual(rows[0][:3], ("jit", "page", "first_ns"))
        self.assertEqual(round(rows[0][5], 2), 135.82)

    def test_incomplete(self):
        self.data["samples"].pop()
        with self.assertRaises(ValueError):
            list(summarize(self.data))

    def test_reversed(self):
        rows = self.data["samples"]
        rows[:2] = rows[:2][::-1]
        with self.assertRaises(ValueError):
            list(summarize(self.data))
