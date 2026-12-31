import json
import os
from pathlib import Path
import tempfile
import unittest

from import_gc import COUNT, MODES, ROUNDS, VARIANTS, compare
from restart_heap_probe import instrument


class ImportGC(unittest.TestCase):
    def test_only_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root/"@absolutejs/absolute/dist/cli"
            cli.mkdir(parents=True)
            compiler = cli/"compile-test.js"
            original = "const mod = await SERVER_MODULE(runtimeDir);"
            cache = root/"cache"
            cache.write_text(original)
            os.link(cache, compiler)
            instrument(root, minimal=True)
            self.assertEqual(cache.read_text(), original)
            self.assertEqual(compiler.read_text(), original+
                             ' if (process.env.CRM_HEAP_GC === "sync") Bun.gc(true);')

    def test_pairs(self):
        data = json.loads((Path(__file__).parent/"results/import-gc.json").read_text())
        rows = data["rows"]
        self.assertEqual(len(data["builds"]), COUNT*2)
        self.assertEqual(len(rows), ROUNDS*12)
        for variant in VARIANTS:
            for cold in (True,False):
                compare(rows, variant, cold, "peak_kib")
                compare(rows, variant, cold, "client_ns")
            for i in range(ROUNDS):
                for first in MODES:
                    seq = [r for r in rows if (r["variant"],r["pair"],r["first"]) == (variant,i,first)]
                    self.assertEqual([r["turn"] for r in seq],[0,1,2])
                    self.assertEqual([r["mode"] for r in seq[:2]], [first,first])
                    self.assertNotEqual(seq[2]["mode"], first)
                    self.assertTrue(all(r["client_ns"]>0 and r["peak_kib"]>0 for r in seq))
            for build in range(COUNT):
                fresh = [r for r in rows if r["variant"]==variant and r["turn"]==0
                         and r["pair"]%COUNT==build]
                self.assertEqual(sum(r["mode"]=="sync" for r in fresh[::2]),len(fresh)//4)
        with self.assertRaises(ValueError):
            compare(rows+rows[:1], rows[0]["variant"], True, "peak_kib")
