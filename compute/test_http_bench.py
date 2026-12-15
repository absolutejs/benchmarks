from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase

from http_bench import CASES, DURATION, MODES, ORDER, report


class ReportTests(TestCase):
    def setUp(self):
        self.data = {
            "smoke": False,
            "duration": DURATION,
            "cases": [
                {
                    "source": source,
                    "connections": n,
                    "rows": [
                        {
                            "mode": MODES[k],
                            "block": i,
                            "count": 250,
                            "ms": DURATION,
                            "rps": 100,
                            "serverUsPerRequest": 9000,
                            "p50us": 10000,
                            "p95us": 15000,
                            "p99us": 18000,
                            "serverPeakMiB": 100,
                            "clientCpuPct": 2,
                            "otherBusyPct": [1, 1],
                            "memoryPressurePct": 0,
                        }
                        for i, order in enumerate(ORDER)
                        for k in order
                    ],
                }
                for source, n in CASES
            ],
        }

    def render(self):
        out = StringIO()
        with redirect_stdout(out):
            report(self.data)
        return out.getvalue()

    def test_noisy_cases_do_not_emit_ratios(self):
        self.assertEqual(self.render().count("rust-process/ts-thread"), 6)
        self.data["cases"][0]["rows"][0]["clientCpuPct"] = 90
        self.assertIn("REJECTED", self.render())
        self.assertEqual(self.render().count("rust-process/ts-thread"), 5)

    def test_smoke_partial_and_inconsistent_runs(self):
        self.data["smoke"] = True
        self.assertRaises(ValueError, self.render)
        self.data["smoke"] = False
        rows = self.data["cases"][0]["rows"]
        rows[0]["count"] = 900
        self.assertRaises(ValueError, self.render)
        rows.pop()
        self.assertRaises(ValueError, self.render)

    def test_ratios_pair_modes_by_block_and_use_unrounded_rates(self):
        from http_bench import ratios

        rows = self.data["cases"][0]["rows"]
        for row in rows:
            if row["mode"] == "rust-process":
                row["count"] += row["block"] + 1
                row["rps"] = round(row["count"] * 1000 / row["ms"])
        for actual, expected in zip(
            ratios(rows, "rust-process", "ts-thread"),
            [1.004, 1.008, 1.012, 1.016],
            strict=True,
        ):
            self.assertAlmostEqual(actual, expected)
        self.assertIn("rust-process/ts-thread 1.010x [1.004, 1.016]", self.render())
