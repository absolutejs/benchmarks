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
