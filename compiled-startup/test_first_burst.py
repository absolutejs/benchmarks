import json
from pathlib import Path
import unittest

from first_burst import API, check
from first_burst_stats import groups


def load(name="first-burst"):
    return json.loads((Path(__file__).parent/"results"/(name+".json")).read_text())


class FirstBurst(unittest.TestCase):
    def test_saved_series(self):
        for name, count in (("first-burst", 9), ("first-burst-gc", 4)):
            self.assertEqual(len(groups(load(name))), count)

    def test_missing_pair(self):
        data = load()
        data["rows"].pop()
        with self.assertRaises(ValueError):
            groups(data)

    def test_partial_overlap(self):
        data = load()
        row = next(r for r in data["rows"] if r["work"] == "mixed")
        row["first"][0] = [0, 1]
        with self.assertRaises(ValueError):
            groups(data)

    def test_reject_wrong_payload(self):
        for path in ("/html", "/htmx", "/angular", API):
            with self.assertRaises(ValueError):
                check(path, 200, b"{}")
        with self.assertRaises(ValueError):
            check("/html", 200, " >AbsoluteJS CRM Example — HTMX< Lead capture form<form</html>".encode())
