from collections import Counter
import json
from pathlib import Path
import unittest

from crm_stats import median_interval, summary
from crm_warm import GROUPS, ROUNDS, STATES, VERSIONS, elapsed, schedule


class WarmCRM(unittest.TestCase):
    def test_balanced(self):
        pairs = list(schedule())
        self.assertEqual(len(pairs), ROUNDS*len(GROUPS))
        for group in GROUPS:
            selected = [(n,i,v[0]) for n,(i,g,v) in enumerate(pairs) if g == group]
            self.assertEqual([i for _,i,_ in selected],list(range(ROUNDS)))
            self.assertEqual(Counter(n%3 for n,_,_ in selected),dict.fromkeys(range(3),ROUNDS//3))
            self.assertEqual(Counter(v for _,_,v in selected),dict.fromkeys(VERSIONS,ROUNDS//2))

    def test_estimator(self):
        self.assertEqual(median_interval(range(1,49)), (17,32))
        rows = [dict(iteration=i, group=g, version=v, first_ms=10+(v=="before"),
                     tcp_ms=7, rss_kib=1024, peak_rss_kib=2048)
                for i,g,order in schedule() for v in order]
        result = summary(rows)["clean"]
        self.assertEqual(result["interval"],(-1,-1))
        self.assertEqual(result["faster"],ROUNDS)
        self.assertEqual(result["by_order"],[-1,-1])
        with self.assertRaises(ValueError):
            summary(rows[1:])

    def test_stage_units(self):
        for duration, value in [("577.27ms",.57727),("1m 7s",67),("7.2s",7.2)]:
            self.assertAlmostEqual(elapsed(f"stage\033[0m ({duration})","stage"),value)

    def test_record(self):
        data = json.loads((Path(__file__).parent/"results/crm-warm.json").read_text())
        self.assertEqual(set(summary(data["samples"])), set(GROUPS))
        for row in data["samples"]:
            self.assertGreater(row["first_ms"],row["tcp_ms"])
            self.assertGreaterEqual(row["peak_rss_kib"],row["rss_kib"])
        builds = data["builds"]
        self.assertEqual(len(builds),12)
        self.assertEqual({(b["version"],b["mode"],b["state"]) for b in builds},
                         {(v,m,s) for v in VERSIONS for m in ("jit","aot") for s in STATES})
        for b in builds:
            self.assertGreater(b["peak_kib"],0)
            self.assertGreater(b["seconds"],b["compile_seconds"])
            self.assertEqual(set(b["artifacts"]),{"jit"} if b["mode"] == "jit" else {"aot","shared"})
        original = {b["source"] for b in builds if b["state"] != "edited"}
        edited = {b["source"] for b in builds if b["state"] == "edited"}
        self.assertEqual((len(original),len(edited)),(1,1))
        self.assertTrue(original.isdisjoint(edited))

    def test_jit_repeats(self):
        from crm_jit_repeat import PAIRS
        results = Path(__file__).parent/"results"
        data = json.loads((results/"crm-jit-repeat.json").read_text())
        first = json.loads((results/"crm-warm.json").read_text())
        edited = {b["source"] for b in first["builds"] if b["state"] == "edited"}
        self.assertEqual(edited,{data["source"]})
        expected = [(i,v) for i in range(PAIRS)
                    for v in (VERSIONS if i%2 == 0 else VERSIONS[::-1])]
        self.assertEqual([(r["iteration"],r["version"]) for r in data["builds"]],expected)
        for row in data["builds"]:
            self.assertGreater(row["peak_kib"],0)
            self.assertGreater(row["seconds"],row["assets_seconds"])
            self.assertRegex(row["sha256"],"^[0-9a-f]{64}$")
