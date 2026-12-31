import json
from pathlib import Path
import unittest

from signed_maps import BUILDS, ROUNDS, VARIANTS, paired


def data(name):
    return json.loads((Path(__file__).parent/"results"/(name+".json")).read_text())


class SignedMaps(unittest.TestCase):
    def test_median_of_differences(self):
        rows = [dict(pair=i, variant=v, x=value)
                for i, pair in enumerate([(1, 11), (10, 12), (100, 10)])
                for v, value in zip(VARIANTS, pair)]
        self.assertEqual(paired(rows, 3, "x"), (10, 11, 2, 1))
        with self.assertRaises(ValueError):
            paired(rows[:-1]+[rows[0]], 3, "x")

    def test_coverage(self):
        results = data("signed-maps")
        builds = results["builds"]
        paired(builds, BUILDS, "seconds")
        for row in builds:
            self.assertGreater(row["seconds"], 0)
            self.assertGreater(row["peak_kib"], 0)
            self.assertEqual(row["diagnostics"] > 0, row["variant"] == "private")
        for cold in (True, False):
            rows = [r for r in results["rows"] if r["cold"] is cold]
            paired(rows, ROUNDS, "client_ns")
            for row in rows:
                self.assertGreater(row["client_ns"], 0)
                self.assertGreater(row["peak_kib"], 0)
                self.assertEqual(row["build"], row["pair"] % BUILDS)
            for i in range(BUILDS):
                order = [r["variant"] for r in rows if r["build"] == i]
                self.assertEqual(order[:2], order[2:][::-1])

    def test_deployments(self):
        rows = data("signed-integrity")
        paired(rows, BUILDS, "deployed")
        for row in rows:
            self.assertEqual(row["deployed"] + row["archived"], 28554)
            self.assertEqual(row["archived"], 6491 if row["variant"] == "private" else 0)
