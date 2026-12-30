import json
from pathlib import Path
import unittest

from angular_memory import AOT, BUILDS, CLIENT, PROBES, SERVER


class TestAngularMemory(unittest.TestCase):
    def test_experiment(self):
        samples = json.loads((Path(__file__).parent/"results/angular-memory.json").read_text())
        self.assertEqual([row["name"] for row in samples], PROBES + BUILDS)
        self.assertEqual(len({row["vendor_sha256"] for row in samples}), 1)
        for row in samples:
            self.assertGreater(row["seconds"], 0)
            self.assertGreater(row["peak_kib"], 0)
            steps = row["steps"]
            for stage, n in [(AOT, 2), (CLIENT, 1), (SERVER, 1)]:
                events = [s["event"] for s in steps if s["stage"] == stage]
                self.assertEqual(events, ["phase-start", "phase-end"] * n)
            labels = [s["stage"] for s in steps if s["event"] == "probe"]
            self.assertEqual(labels, ["before", "ready", "finished"] if row["name"] in PROBES else [])
            vendors = [s["event"] for s in steps if s["stage"] in (CLIENT, SERVER)]
            if "serial" in row["name"]:
                self.assertEqual(vendors, ["phase-start", "phase-end"] * 2)
            else:
                self.assertEqual(vendors, ["phase-start"] * 2 + ["phase-end"] * 2)
