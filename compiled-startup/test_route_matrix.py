from pathlib import Path
import tempfile
import unittest

from route_matrix import CASES, MIXED, summarize


class MatrixTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write("statuses", [k+" 0" for k in CASES])
        for k in CASES:
            self.write(k+".log", [k+" site passed",k+" site.aot passed"])
        self.write("native.log", ["1 pass", "64 expect() calls"])
        lines = []
        for mode in ("jit","aot","aot.aot"):
            lines.extend([*MIXED,mode+" mixed checks passed"])
        self.write("mixed.log",lines)

    def write(self, name, lines):
        (self.root/name).write_text("\n".join(lines)+"\n")

    def test_all_cases(self):
        self.assertEqual(tuple(summarize(self.root)), CASES)

    def test_missing_format(self):
        self.write("react.log", ["react site passed"])
        with self.assertRaises(ValueError):
            summarize(self.root)

    def test_skipped_native(self):
        self.write("native.log", ["1 skip"])
        with self.assertRaises(ValueError):
            summarize(self.root)

    def test_mixed_missing_wasm(self):
        file = self.root/"mixed.log"
        file.write_text(file.read_text().replace("wasm 200 42","",1))
        with self.assertRaises(ValueError):
            summarize(self.root)

    def test_unexpected_drift(self):
        with (self.root/"vue.log").open("a") as log:
            log.write("[elysia-aot] compiled at runtime\n")
        with self.assertRaises(ValueError):
            summarize(self.root)
