import json
from pathlib import Path
import unittest

from restart_rss import BUILDS, PAIRS, VARIANTS, paired


class Restarts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((Path(__file__).parent/"results/restart-rss.json").read_text())

    def test_balance(self):
        paired(self.data["builds"], BUILDS, "binary")
        for group, count in (("rows", PAIRS), ("controls", BUILDS*4)):
            rows = self.data[group]
            paired(rows, count, "peak_kib")
            for i in range(BUILDS):
                block = rows[i*2*count//BUILDS:(i+1)*2*count//BUILDS]
                self.assertEqual(sum(r["variant"] == VARIANTS[0] for r in block[::2]),
                                 count//BUILDS//2)
                for a,b in zip(block[::2], block[1::2]):
                    self.assertEqual(a["pair"], b["pair"])
                    self.assertGreater(min(a["client_ns"], b["client_ns"]), 0)

    def test_accounting(self):
        for row in self.data["rows"]:
            high = row["high"]
            self.assertGreater(row["samples"], 1)
            self.assertEqual(high["rss"], high["anon"]+high["file"]+high["shared"])
            for stage in ("ready", "end", "idle"):
                s = row[stage]
                self.assertGreater(s["rss"], s["anon"])
                self.assertGreater(s["binary"], 0)
                self.assertGreater(s["pss"], 0)
