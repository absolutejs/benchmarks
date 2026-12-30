import json
from pathlib import Path
import unittest

from archive_probe import summarize
from native_results import validate

RESULTS = Path(__file__).parent/"results"


class ArchiveChecks(unittest.TestCase):
    def test_matched_runs(self):
        data = json.loads((RESULTS/"archive.json").read_text())
        self.assertEqual(len(set(data["artifacts"].values())), 2)
        for row in data["samples"]:
            self.assertGreater(row["peak_kib"], 0)
            phases = [row[key] for key in ("load", "bind", "listen", "connect", "first")]
            self.assertEqual(phases, sorted(phases))
        self.assertEqual(len(list(summarize(data))), 8)
        data["samples"][0]["round"] += 1
        with self.assertRaises(ValueError):
            list(summarize(data))

    def test_reuse_and_independent_invalidations(self):
        builds = json.loads((RESULTS/"native-reuse.json").read_text())["builds"]
        self.assertEqual([k for k, v in builds.items() if v["reused"]], ["repeat"])
        validate(builds)
        builds["native"]["sha256"]["aot.aot"] = builds["repeat"]["sha256"]["aot.aot"]
        with self.assertRaises(ValueError):
            validate(builds)
