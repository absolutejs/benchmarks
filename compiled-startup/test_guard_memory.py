import json
from pathlib import Path
import unittest

from guard_memory_stats import summarize


def load(name):
    return json.loads((Path(__file__).parent / "results" / (name + ".json")).read_text())


class GuardMemory(unittest.TestCase):
    def test_matched_changes(self):
        data = load("guard-memory")
        for row in data["rows"]:
            row["points"]["92"]["Rss"] = 4096 if row["revision"] == "old" else 5120
        summary = list(summarize(data))
        self.assertIn(("92", "Rss", 4, 5, 1, 1, 1, 8), summary)

    def test_short_burst(self):
        data = load("guard-early-idle")
        self.assertEqual(data["sha256"], load("guard-memory")["sha256"])
        self.assertEqual({r[0] for r in summarize(data)}, {"connected", "1", "92", "idle1", "idle5"})

    def test_wrong_order(self):
        data = load("guard-memory")
        data["rows"].reverse()
        with self.assertRaises(ValueError):
            list(summarize(data))

    def test_missing_idle_point(self):
        data = load("guard-memory")
        del data["rows"][0]["points"]["idle5"]
        with self.assertRaises(ValueError):
            list(summarize(data))

    def test_probe(self):
        data = load("guard-route-probe")
        self.assertEqual({r[0] for r in summarize(data)}, {"connected", "1", "92", "512"})
        data["rows"][1]["routes"] = 0
        with self.assertRaises(ValueError):
            list(summarize(data))

    def test_replay(self):
        import contextlib
        import io
        from unittest.mock import patch
        from guard_memory import run

        for name in ("guard-route-probe", "guard-memory", "guard-early-idle"):
            data = load(name)
            rows = iter(data["rows"])
            hashes = data["sha256"]
            diagnostic = "probe" in hashes

            def replay(binary, paths, probe=None, early=False):
                row = next(rows)
                self.assertEqual(paths[0], row["first"])
                if diagnostic:
                    self.assertEqual(binary.parent.name, "old")
                    self.assertEqual(probe, row["revision"] == "read")
                    return row["points"], row["routes"]
                self.assertEqual(binary.parent.name, row["revision"])
                self.assertEqual(early, data.get("early", False))
                return row["points"]

            with patch("guard_memory.sample", replay), patch("guard_memory.digest",
                    side_effect=hashes.values()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(run(Path("."), diagnostic, data.get("early", False)), data)
