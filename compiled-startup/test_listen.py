import json
from pathlib import Path
import unittest

from listen_stats import summarize
from listen_probe import ROUNDS, BUILDS


class ListenResults(unittest.TestCase):
    def test_matched_artifacts_and_phases(self):
        hashes = []
        for name in ("listen", "listen-retained"):
            data = json.loads((Path(__file__).parent/"results"/(name+".json")).read_text())
            hashes.append(data["artifacts"])
            self.assertEqual(set(data["artifacts"]), set(BUILDS))
            self.assertEqual(len(data["samples"]), ROUNDS * len(BUILDS))
            for row in data["samples"]:
                times = [row[k] for k in ("load", "bind", "listen", "connect", "first")]
                self.assertGreater(times[0], 0)
                self.assertEqual(times, sorted(times))
            self.assertEqual(len(list(summarize(data))), 14)
            data["samples"].pop()
            with self.assertRaises(ValueError):
                list(summarize(data))
        self.assertEqual(*hashes)
