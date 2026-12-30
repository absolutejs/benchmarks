import json
from pathlib import Path
import unittest

from crm_launch import VERSIONS, MODES
from matrix_report import FRAMEWORKS, browser
from tempfile import TemporaryDirectory

RESULTS = Path(__file__).parent/"results"


class TestProductionMatrix(unittest.TestCase):
    def test_six_frameworks(self):
        data = json.loads((RESULTS/"production-matrix.json").read_text())
        self.assertEqual({tuple(r) for r in data["offline"]},
                         {(f, m) for f in FRAMEWORKS[:4] for m in ("site", "site.aot")})
        self.assertEqual(set(data["pages"]), set(VERSIONS))
        for modes in data["pages"].values():
            self.assertEqual(set(modes), {"start", *MODES})
            for row in modes.values():
                self.assertEqual(set(row["browser"]), set(FRAMEWORKS))
                self.assertTrue(set(row["browser"].values()) <= {"passed", "effect_orphan", "timeout"})
                self.assertIsInstance(row["invalid_fetch"], bool)
                self.assertIsInstance(row["server_exit"], bool)
        suites = data["integration"]
        self.assertEqual(len(suites), 19)
        self.assertEqual(sum(row["pass"] for row in suites.values()), 113)
        for name in FRAMEWORKS:
            self.assertIn("hmr/frameworks/"+name+"-hmr", suites)
        self.assertEqual(suites["compile"]["pass"], 15)
        for row in suites.values():
            self.assertGreater(row["pass"], 0)
            self.assertEqual(row["fail"], 0)

    def test_missing_checks_and_server_errors(self):
        with TemporaryDirectory() as temp:
            log = Path(temp)/"run.log"
            lines = ["Testing jit", "fetch() URL is invalid", "Server exited with code 1",
                     "react TimeoutError: page.waitForFunction", "vue passed",
                     "svelte TimeoutError: effect_orphan", "angular passed", "html passed"]
            log.write_text("\n".join(lines))
            with self.assertRaises(ValueError):
                browser(log)
            log.write_text("\n".join([*lines, "htmx passed"]))
            row = browser(log)["jit"]
            self.assertTrue(row["invalid_fetch"])
            self.assertTrue(row["server_exit"])
            self.assertEqual(row["browser"]["react"], "timeout")
            self.assertEqual(row["browser"]["svelte"], "effect_orphan")

    def test_crm_pairs(self):
        data = json.loads((RESULTS/"crm-production.json").read_text())
        self.assertEqual(set(data["builds"]), set(VERSIONS))
        for build in data["builds"].values():
            self.assertEqual(set(build["artifacts"]), set(MODES))
            self.assertGreater(build["tree"]["files"]["packages"], 0)
        after = data["builds"]["after"]
        self.assertEqual(after["angular_aot"], 0)
        self.assertEqual(after["tree"]["mismatches"], [])
        self.assertEqual(after["tree"]["dependencies_sha256"], after["tree"]["source_sha256"])
        self.assertEqual(len(data["samples"]), 32)
        for i in range(4):
            order = MODES[i%3:] + MODES[:i%3]
            versions = VERSIONS if i%2 == 0 else VERSIONS[::-1]
            actual = [r for r in data["samples"] if r["iteration"] == i]
            self.assertEqual([(r["mode"], r["version"], r["cache"]) for r in actual],
                             [(m, v, c) for m in order for v in versions
                              for c in (("fresh", "restart") if m == "jit" else ("fresh",))])
            for row in actual:
                self.assertGreater(row["first_ms"], row["tcp_ms"])
                self.assertGreater(row["peak_rss_kib"], 0)

    def test_baseline_react_exception_is_exact(self):
        from jit_compare import inventory
        with TemporaryDirectory() as temp:
            root = Path(temp)
            name = "react-dom/cjs/react-dom-server-legacy.browser.production.js"
            for tree in ("build", "runtime"):
                path = root/tree/"node_modules"/name
                path.parent.mkdir(parents=True)
                path.write_bytes(b"original")
            path.write_bytes(b"[object Object]")
            args = (root/"runtime", root/"build")
            for kwargs in ({}, {"baseline": True}, {"crm_baseline": True}):
                with self.assertRaises(ValueError):
                    inventory(*args, **kwargs)
            data = inventory(*args, baseline=True, crm_baseline=True)
            self.assertEqual(data["mismatches"][0]["path"], name)
            path.write_bytes(b"different")
            with self.assertRaises(ValueError):
                inventory(*args, baseline=True, crm_baseline=True)

    def test_fixed_crm(self):
        from crm_result import check_modes
        data = json.loads((RESULTS/"crm-fixed.json").read_text())
        pages = data["pages"]
        start = {"start": pages.pop("start")}
        check_modes(pages, start)
        self.assertEqual(set(data["build"]["artifacts"]), set(MODES))
        pages["jit"]["invalid_fetch"] = True
        with self.assertRaises(ValueError):
            check_modes(pages, start)
        pages["jit"]["invalid_fetch"] = False
        pages["shared"]["browser"]["vue"] = "timeout"
        with self.assertRaises(ValueError):
            check_modes(pages, start)
