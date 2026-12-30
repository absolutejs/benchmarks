import json
from pathlib import Path
import unittest


class TestRuntimeEntry(unittest.TestCase):
    def test_mixed_bundles(self):
        result = json.loads((Path(__file__).parent/"results/runtime-entry.json").read_text())
        before, after = [result["builds"][v] for v in ("before", "after")]
        self.assertEqual(before["angular_aot"], 2)
        self.assertEqual(after["angular_aot"], 0)
        self.assertEqual(after["angular_vendor"], 0)
        self.assertTrue(after["angular_jit"])
        for field in ("server", "executable"):
            self.assertLess(after[field], before[field])
        for build in (before, after):
            self.assertEqual(build["tree"]["mismatches"], [])
            self.assertEqual(build["tree"]["source_sha256"], build["tree"]["dependencies_sha256"])
        self.assertEqual(len(result["samples"]), 24)
        for i in range(6):
            versions = ("after", "before") if i % 2 else ("before", "after")
            self.assertEqual([(r["version"], r["cache"]) for r in result["samples"]
                              if r["iteration"] == i],
                             [(v, c) for v in versions for c in ("fresh", "restart")])
