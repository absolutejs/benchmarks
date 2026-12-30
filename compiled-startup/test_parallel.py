import json
from pathlib import Path
import unittest

RESULTS = Path(__file__).parent/"results"


class TestParallel(unittest.TestCase):
    def test_launches(self):
        data = json.loads((RESULTS/"mixed-parallel.json").read_text())
        self.assertEqual([b["version"] for b in data["builds"]], ["before"]*2 + ["after"]*2)
        for version in ("jit", "standalone", "shared"):
            cold, warm = data[version]["cold"], data[version]["warm"]
            self.assertGreaterEqual(cold["max_staging"], 2)
            self.assertEqual(warm["max_staging"], 0)
            self.assertEqual(len(cold["rows"]), 3)
            self.assertEqual(len(warm["rows"]), 2)
            for row in cold["rows"] + warm["rows"]:
                self.assertGreater(row["first_ms"], row["tcp_ms"])
        tree = data["jit"]["inventory"]
        self.assertEqual(tree["mismatches"], [])
        self.assertEqual(tree["source_sha256"], tree["dependencies_sha256"])

    def test_packing(self):
        rows = [line.split() for line in (RESULTS/"packing-memory.txt").read_text().splitlines()]
        self.assertEqual([r[0] for r in rows], ["before", "after", "after", "before"]*2)
        self.assertEqual(len({(r[1], r[2], r[5]) for r in rows}), 1)
        self.assertGreater(int(rows[0][2]), 0)
        for r in rows:
            self.assertGreater(float(r[3]), 0)
            self.assertGreater(int(r[4]), 0)

    def test_traces(self):
        data = json.loads((RESULTS/"compile-memory.json").read_text())
        for version in ("before", "after"):
            rows = data[version]["steps"]
            stages = [r["stage"] for r in rows if r["event"] == "compile-stage"]
            self.assertEqual(stages, ["assets", "server-bundle", "prerender",
                                      "entrypoint", "standalone-binary", "complete"])
