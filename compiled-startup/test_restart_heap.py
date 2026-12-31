import json
import os
from pathlib import Path
import tempfile
import unittest

from restart_heap import COUNT, MODES, STAGES, VARIANTS, WORK, parse
from restart_heap_probe import instrument


class RestartHeap(unittest.TestCase):
    def test_detaches_hardlinks(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            cli = folder/"@absolutejs/absolute/dist/cli"
            cli.mkdir(parents=True)
            cache = folder/"cache"
            source = """
const server = Bun.serve({
const { configPath, runtimeDir } = await materializeRuntimeFiles();
const mod = await SERVER_MODULE(runtimeDir);
if (runtimeFetch) return runtimeFetch(request);
"""
            cache.write_text(source)
            compiler = cli/"compile-test.js"
            os.link(cache, compiler)
            instrument(folder)
            self.assertEqual(cache.read_text(), source)
            self.assertIn("CRM_HEAP", compiler.read_text())

    def test_incomplete_probe(self):
        with self.assertRaises(ValueError):
            parse(b'CRM_HEAP {"stage":"ready"}')

    def test_results(self):
        data = json.loads((Path(__file__).parent/"results/restart-heap.json").read_text())
        rows = data["rows"]
        count = COUNT*len(WORK["mixed"])
        self.assertEqual(len(rows), count*4)
        self.assertEqual({(r["pair"],r["mode"],r["variant"]) for r in rows},
                         {(i,m,v) for i in range(count) for m in MODES for v in VARIANTS})
        for row in rows:
            self.assertEqual(tuple(row["counters"]), STAGES)
            last = 0
            for s in row["counters"].values():
                self.assertGreater(s["ns"], last)
                last = s["ns"]
                for k in ("heapSize","heapCapacity","heapTotal","rss","allocated","committed"):
                    self.assertGreater(s[k], 0)
            self.assertGreater(row["counters"]["idle"]["ns"]-row["counters"]["end"]["ns"],
                               490_000_000)
