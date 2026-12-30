import json
from pathlib import Path
import unittest

from api_hooks import CASES, ROUNDS, schedule, summarize


class HookTests(unittest.TestCase):
    def test_balanced_order(self):
        for case in CASES:
            for mode in ("jit", "aot"):
                revisions = [r for _, c, m, r in schedule() if (c, m) == (case, mode)]
                self.assertEqual(len(revisions), 2*ROUNDS)
                self.assertEqual(revisions[::2].count("old"), ROUNDS//2)
                for a, b in zip(revisions[::2], revisions[1::2], strict=True):
                    self.assertEqual({a, b}, {"old", "new"})

    def test_recorded_measurements(self):
        data = json.loads((Path(__file__).parent/"results/api-hooks.json").read_text())
        self.assertEqual(len(list(summarize(data))), 28)
        data["rows"][0]["result"]["n"] = 12000
        with self.assertRaises(ValueError):
            list(summarize(data))
        data["rows"][0]["result"]["n"] = 60000
        data["rows"].pop()
        with self.assertRaises(ValueError):
            list(summarize(data))
