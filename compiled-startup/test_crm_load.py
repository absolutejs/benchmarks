from copy import deepcopy
import json
from pathlib import Path
import unittest

import crm_ssr_pairs as pairs
from crm_load import MODES, BUILDS, WORK, order
from crm_load_stats import summary, memory_summary, check_run
from crm_mappings import mappings, summarize as mapping_summary


class CrmLoadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads((Path(__file__).parent/"results/crm-load.json").read_text())

    def test_coverage_and_balance(self):
        self.assertEqual(set(self.result["artifacts"]), {*BUILDS, *MODES, "runtime"})
        self.assertEqual(len(set(self.result["artifacts"].values())), 7)
        modes = [mode for _, mode in order()]
        for i in range(len(MODES)):
            self.assertCountEqual(modes[i::len(MODES)], MODES)
        report = summary(self.result)
        for mode in MODES:
            for name in WORK:
                self.assertGreater(report["modes"][mode][name]["rps"], 0)

    def test_reject_partial_or_repeated_run(self):
        bad = deepcopy(self.result)
        bad["runs"][1] = bad["runs"][0]
        with self.assertRaises(ValueError):
            summary(bad)
        rows = bad["launches"]
        rows[1] = rows[0]
        with self.assertRaises(ValueError):
            memory_summary(rows)

    def test_reject_inconsistent_rate_latency_or_count(self):
        for field, value in [("seconds", 1), ("rps", 1), ("p95_us", 0), ("count", 1)]:
            run = deepcopy(self.result["runs"][0])
            phase = run["phases"]["ssr"]
            target = phase if field in phase else phase["all"]
            target[field] = value
            with self.assertRaises(ValueError):
                check_run(run)

    def test_paired_delta_orientation(self):
        rows = deepcopy(self.result["launches"])
        for row in rows:
            row["first"]["peak"] = 1000*row["round"]+int(row["mode"].startswith("after"))
        for group in memory_summary(rows).values():
            self.assertEqual(group["first"]["peak"]["pairs"], [1, 1])

    def test_mappings_use_same_binaries(self):
        path = Path(__file__).parent/"results/crm-mappings.json"
        data = json.loads(path.read_text())
        self.assertEqual(data["artifacts"], {k: self.result["artifacts"][k] for k in BUILDS})
        self.assertEqual(len(list(mapping_summary(data))), 8)
        self.assertEqual(len({(r["round"], r["mode"]) for r in data["rows"]}), len(data["rows"]))

    def test_binary_segments(self):
        text = """1000-2000 r--p 0000 00:01 1 /site
Rss: 2 kB
2000-3000 r-xp 1000 00:01 1 /site
Rss: 3 kB
3000-4000 r-xp 2000 00:01 1 /site
Rss: 4 kB
4000-5000 r--p 3000 00:01 1 /site
Rss: 1 kB
5000-6000 r--p 4000 00:01 2 /other
Rss: 4 kB"""
        self.assertEqual(mappings(text, "/site", 8192),
                         dict(runtime_data=2, runtime_code=3, payload_code=4, payload_data=1))
        with self.assertRaises(ValueError):
            mappings(text, "/site", 8000)

    def test_alternating_ssr_pairs(self):
        path = Path(__file__).parent/"results/crm-ssr-pairs.json"
        data = json.loads(path.read_text())
        self.assertEqual(data["artifacts"], {k: self.result["artifacts"][k] for k in pairs.MODES})
        self.assertEqual(len(list(pairs.summarize(data))), 4)
        for row in data["rows"]:
            phase = row["phase"]
            self.assertEqual(set(phase["routes"]), set(WORK["ssr"][1]))
            self.assertEqual(phase["all"]["count"], sum(s["count"] for s in phase["routes"].values()))
            self.assertGreaterEqual(phase["seconds"], pairs.SECONDS)
            self.assertAlmostEqual(phase["rps"], phase["all"]["count"]/phase["seconds"])
        data["rows"].pop()
        with self.assertRaises(ValueError):
            list(pairs.summarize(data))
