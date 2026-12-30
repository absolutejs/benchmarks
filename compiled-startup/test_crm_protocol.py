import json
from pathlib import Path
import unittest

from crm_protocol import CASES, OMIT, ROUNDS, schedule, summary, values


class ProtocolTests(unittest.TestCase):
    def test_order(self):
        for case in CASES:
            for revision in ("new",) if case in OMIT else ("old", "new"):
                modes = [m for i,c,m,r in schedule() if c == case and r == revision]
                self.assertEqual(modes, ["jit", "aot", "aot", "jit"]*(ROUNDS//2))
            if case not in OMIT:
                for mode in ("jit", "aot"):
                    revs = [r for i,c,m,r in schedule() if c == case and m == mode]
                    self.assertEqual(revs, ["old", "new", "new", "old"]*(ROUNDS//2))

    def test_evidence(self):
        data = json.loads((Path(__file__).parent/"results/crm-protocol.json").read_text())
        self.assertEqual(len(list(summary(data))), 44)
        data["rows"].pop()
        with self.assertRaises(ValueError):
            list(summary(data))

    def test_reject_missing_route(self):
        with self.assertRaises(ValueError):
            values("ssr", {"all": dict(count=10, p50_us=1, p95_us=3, p99_us=4), "routes": {}})

    def test_reject_failed_omission(self):
        with self.assertRaises(ValueError):
            values("asset-cache", {"omissions": 0})
