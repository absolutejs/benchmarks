import contextlib
import io
import json
from pathlib import Path
import unittest

from live_guard import validate
from live_guard_stats import report


class GuardCost(unittest.TestCase):
    def setUp(self):
        result = Path(__file__).with_name("results") / "live-guard.json"
        self.data = json.loads(result.read_text())

    def test_complete(self):
        with contextlib.redirect_stdout(io.StringIO()) as text:
            report(self.data)
        self.assertEqual(len(text.getvalue().splitlines()), 25)
        for row in self.data["samples"]:
            warning = b"GET /page differs, compiled at runtime" if row["fallback"] else b""
            self.assertEqual(validate(row["case"], row["mode"],
                                      {k: row[k] for k in ("guards", "renders")}, warning), row["fallback"])

    def test_invalid_pairs(self):
        rows = self.data["samples"]
        rows[0] = rows[1]
        with self.assertRaises(ValueError):
            report(self.data)
        rows.pop(0)
        with self.assertRaises(ValueError):
            report(self.data)

    def test_guard_bypass(self):
        with self.assertRaises(RuntimeError):
            validate("allow", "jit", dict(guards=0, renders=0), b"")

    def test_wrong_fallback(self):
        with self.assertRaises(RuntimeError):
            validate("deny", "aot", dict(guards=46, renders=0),
                     b"GET /other differs, compiled at runtime")
