import json
import os
from pathlib import Path
import tempfile
import unittest

from async_gc import BUILD_COUNT, MODES, ORDERS, SECONDS, WORK, summarize
from restart_heap_probe import instrument


class AsyncGC(unittest.TestCase):
    def test_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/"@absolutejs/absolute/dist/cli"
            folder.mkdir(parents=True)
            cache = root/"cache"
            source = "const mod = await SERVER_MODULE(runtimeDir);"
            cache.write_text(source)
            compiler = folder/"compile-test.js"
            os.link(cache, compiler)
            instrument(root, async_gc=True)
            self.assertEqual(cache.read_text(), source)
            self.assertEqual(compiler.read_text(), source+
                ' if (process.env.CRM_HEAP_GC === "sync") Bun.gc(true);'
                ' else if (process.env.CRM_HEAP_GC === "async") Bun.gc(false);')

    def test_throughput_and_percentiles(self):
        stats = summarize([(0,i) for i in range(1,101)])
        self.assertEqual(stats["p99_ns"],99)
        self.assertEqual(stats["p95_ns"],95)
        self.assertEqual(stats["p50_ns"],50.5)
        self.assertEqual(stats["rps"],1e9)

    def test_coverage(self):
        data = json.loads((Path(__file__).parent/"results/async-gc.json").read_text())
        self.assertEqual(len(data["builds"]),BUILD_COUNT)
        rows = data["rows"]
        self.assertEqual(len(rows),len(ORDERS)*len(MODES)*2)
        for i, order in enumerate(ORDERS):
            observed = [(r["mode"],r["cold"]) for r in rows if r["pair"]==i]
            self.assertEqual(observed,[(m,c) for m in order for c in (True,False)])
        for row in rows:
            self.assertGreater(row["requests"],100)
            self.assertEqual(row["requests"]%len(WORK["mixed"]),0)
            self.assertGreaterEqual(row["elapsed_ns"],SECONDS*10**9)
            self.assertAlmostEqual(row["rps"],row["requests"]*1e9/row["elapsed_ns"])
            self.assertGreaterEqual(row["p99_ns"], row["p95_ns"])
            self.assertGreaterEqual(row["p95_ns"], row["p50_ns"])
            self.assertGreater(min(row["peak_kib"],row["first_peak_kib"],row["first_ns"]),0)
