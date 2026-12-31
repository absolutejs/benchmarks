import json
from pathlib import Path
import unittest

from guard_gc import extract
from guard_gc_stats import group, metrics, report


class GuardGC(unittest.TestCase):
    def setUp(self):
        self.header = (b"START M 84kb => EdenCollection, x => 50kb, p=1.0ms (max 1.0), cycle 1.5ms END]\n"
                       b"@guard before 0 20 21 10 22@\n@guard after 137 20 22 10 23@\n"
                       b"@guard policy 0 20 24 10 25@\n@guard ready 0 20 24 10 26@\n")
        self.start = b"START M 60kb => FullCollection, x"

    def test_interrupted_shutdown(self):
        marks, events = extract(self.header + self.start,
                                {"512": len(self.header), "idle": 999}, "normal", True)
        self.assertEqual(marks["policy"], [20, 24, 10, 25])
        self.assertEqual(events, [["boot", "boot", "Eden", 84, 50, 1.5],
                                  ["idle", "unfinished", "Full", 60, None, None]])

    def test_interrupted_burst(self):
        with self.assertRaises(ValueError):
            extract(self.header + self.start, {"92": 999}, "normal", True)

    def test_missing_marker(self):
        with self.assertRaises(ValueError):
            extract(self.header.replace(b"@guard ready", b""), {}, "normal", False)

    def test_wrong_control(self):
        with self.assertRaises(ValueError):
            extract(self.header, {}, "control", False)

    def test_measurements(self):
        folder = Path(__file__).parent / "results"
        traced = json.loads((folder / "guard-gc.json").read_text())
        quiet = json.loads((folder / "guard-gc-quiet.json").read_text())
        self.assertEqual(traced["sha256"], quiet["sha256"])
        for data in (traced, quiet):
            from contextlib import redirect_stdout
            from io import StringIO
            with redirect_stdout(StringIO()) as output:
                report(data)
            self.assertIn("paired vs normal", output.getvalue())
            for rows in group(data).values():
                for row in rows:
                    self.assertGreaterEqual(metrics(row)["max"], metrics(row)["92"])
            data["rows"].pop()
            with self.assertRaises(ValueError):
                group(data)
