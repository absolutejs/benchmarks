import unittest

from bench import combine, pairs, summarize


class Gates(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "block": i,
                "mode": mode,
                "rps": 12000,
                "clientCpuPct": 60,
                "otherBusyPct": [1, 3],
                "memoryPressurePct": 0,
                "p50us": 140,
                "p95us": 350,
                "p99us": 450,
                "serverUsPerRequest": cost,
                "serverPeakMiB": 50,
            }
            for i in range(4)
            for mode, cost in [("elysia", 50 + i), ("absolute", 55 + i)]
        ]

    def test_pairs(self):
        self.assertTrue(summarize(self.rows)["accepted"])
        self.assertEqual(pairs(self.rows)["elysia"], {"medianUs": 5, "rangeUs": [5, 5]})

    def test_noisy(self):
        for key, value in [
            ("rps", 8000),
            ("clientCpuPct", 95),
            ("otherBusyPct", [0, 40]),
            ("memoryPressurePct", 2),
        ]:
            with self.subTest(key=key):
                rows = [*self.rows[:-1], dict(self.rows[-1], **{key: value})]
                self.assertFalse(summarize(rows)["accepted"])

    def test_short(self):
        self.assertFalse(summarize(self.rows[:-1])["accepted"])


class Histogram(unittest.TestCase):
    def test_weighted(self):
        row = combine(
            [
                {"count": 90, "bins": {"20": 90}, "ms": 1000, "clientCpuMs": 1},
                {
                    "count": 10,
                    "bins": {"50": 9, "100": 1},
                    "ms": 1000,
                    "clientCpuMs": 2,
                },
            ]
        )
        self.assertEqual(
            (row["p50us"], row["p95us"], row["p99us"], row["rps"]), (20, 50, 50, 100)
        )
