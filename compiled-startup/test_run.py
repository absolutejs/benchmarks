import unittest
from run import validate, phases
from static_phases import static_phases


class TestRun(unittest.TestCase):
    def test_response_gates(self):
        good = b"angular-42:0 react-42:0 svelte-42:0 vue-42:0"
        validate("mixed", 200, good)
        validate("crm", 200, b'{"contacts":[],"cursorAt":1}')
        for path, code, body in [("mixed", 503, good), ("mixed", 200, good[13:]),
                                 ("crm", 200, b'{"contacts":[]}')]:
            with self.assertRaises(ValueError):
                validate(path, code, body)

    def test_extraction_and_import_do_not_double_count_static(self):
        log = """ABS_PHASE extract 130
ABS_PHASE import 1000
  - create static plugin: 1.10s
ABS_PHASE loaded 2700"""
        self.assertEqual(phases(log, "profile"),
                         dict(extract=870, server_import=1700, static_subset=1100))

    def test_missing_marker_fails(self):
        with self.assertRaises(KeyError):
            phases("ABS_PHASE runtime 1", "verify0")

    def test_static_awaits_exclude_intervening_work(self):
        log = """ABS_PHASE mount 30
ABS_PHASE mounted 91.5
ABS_PHASE compress 113
ABS_PHASE done 118"""
        self.assertEqual(static_phases(log, "profiles"), dict(mount=61.5, compression_scan=5))
        with self.assertRaises(KeyError):
            static_phases("ABS_PHASE mount 0", "profiles")

    def test_verification(self):
        marks = "ABS_PHASE runtime 3\nABS_PHASE program 18\nABS_PHASE probe 22\nABS_PHASE verified 29"
        self.assertEqual(phases(marks, "verify1"), dict(runtime=15, program=4, probe=7))


class TestMatchedCompilers(unittest.TestCase):
    def test_balanced_launch_order(self):
        import collections
        from aot_compare import orders, VERSIONS, MODES

        rounds = list(orders())
        self.assertEqual(len(rounds), 12)
        for position in zip(*rounds):
            counts = collections.Counter(position)
            self.assertEqual(len(counts), len(VERSIONS) * len(MODES))
            self.assertEqual(set(counts.values()), {2})

    def test_data(self):
        import json
        from pathlib import Path
        from aot_compare import orders

        root = Path(__file__).parent / "results"
        data = json.loads((root / "mixed-aot-paired.json").read_text())
        rows = data["samples"]
        self.assertEqual([(r["iteration"], r["version"], r["mode"]) for r in rows],
                         [(i, v, m) for i, order in enumerate(orders()) for v, m in order])
        self.assertTrue(all(r["first_ms"] > r["tcp_ms"] > 0 for r in rows))
        self.assertTrue(all(r["peak_rss_kib"] >= r["rss_kib"] > 0 for r in rows))

    def test_repeat_uses_the_same_artifacts(self):
        import json
        from pathlib import Path
        from aot_compare import orders

        root = Path(__file__).parent / "results"
        first, repeat = [json.loads((root / f"mixed-aot-{name}.json").read_text())
                         for name in ("paired", "repeat")]
        for key in ("sha256", "inputs", "bytes", "cpus"):
            self.assertEqual(first[key], repeat[key])
        self.assertEqual([(r["iteration"], r["version"], r["mode"]) for r in repeat["samples"]],
                         [(i, v, m) for i, order in enumerate(orders()) for v, m in order])

    def test_jit_pairs(self):
        import json
        from pathlib import Path

        root = Path(__file__).parent / "results"
        data = json.loads((root / "mixed-jit-paired.json").read_text())
        before, after = [data["inventory"][v] for v in ("current", "packed")]
        from jit_compare import DEBUG_FILES, DEBUG_STUB
        self.assertEqual(before["source_sha256"], after["source_sha256"])
        self.assertEqual(after["source_sha256"], after["dependencies_sha256"])
        self.assertEqual(after["mismatches"], [])
        self.assertEqual({m["path"] for m in before["mismatches"]}, DEBUG_FILES)
        self.assertEqual({m["sha256"] for m in before["mismatches"]}, {DEBUG_STUB})
        self.assertEqual(before["files"]["packages"], after["files"]["packages"])
        self.assertGreater(before["files"]["packages"], 0)
        self.assertEqual(len(data["samples"]), 24)
        for i in range(6):
            versions = ["current", "packed"]
            if i % 2:
                versions.reverse()
            batch = [r for r in data["samples"] if r["iteration"] == i]
            self.assertEqual([(r["version"], r["cache"]) for r in batch],
                             [(v, cache) for v in versions for cache in ("fresh", "restart")])

    def test_dependency_verification(self):
        from jit_compare import inventory
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for prefix in ("build", "runtime"):
                path = root/prefix/"node_modules"
                path.mkdir(parents=True)
                (path/"opaque").write_bytes(b"\x00\xff")
            inventory(root/"runtime", root/"build")
            file = root/"runtime/node_modules/opaque"
            file.write_bytes(b"\x00\x01")
            with self.assertRaises(ValueError):
                inventory(root/"runtime", root/"build")
            file.unlink()
            with self.assertRaises(ValueError):
                inventory(root/"runtime", root/"build")


class TestRecordedData(unittest.TestCase):
    def test_same_program_in_both_launchers(self):
        import json
        from pathlib import Path

        root = Path(__file__).parent / "results"
        for workload in ("mixed", "crm"):
            run = json.loads((root / f"{workload}-followup.json").read_text())
            pair = json.loads((root / f"{workload}-launchers.json").read_text())
            for name, digest in run["sha256"].items():
                self.assertEqual(pair["sha256"][name], digest)
            for i in range(5):
                modes = [r["mode"] for r in pair["samples"] if r["iteration"] == i]
                expected = ["previous", "current"]
                self.assertEqual(modes, expected[::-1] if i % 2 else expected)

    def test_static_pairs(self):
        import json
        from pathlib import Path

        root = Path(__file__).parent / "results"
        for workload in ("mixed", "crm"):
            data = json.loads((root / f"{workload}-static.json").read_text())
            self.assertEqual(data["workload"], workload)
            self.assertNotEqual(data["sha256"]["profiles"], data["sha256"]["optimized"])
            for i in range(4):
                batch = [r for r in data["samples"] if r["iteration"] == i]
                modes = ["profiles", "optimized"]
                if i % 2:
                    modes.reverse()
                self.assertEqual([(r["mode"], r["cache"]) for r in batch],
                                 [(mode, state) for mode in modes for state in ("fresh", "restart")])
                for row in batch:
                    self.assertEqual(set(row["phases_ms"]), {"mount", "compression_scan"})
                    self.assertLess(sum(row["phases_ms"].values()), row["first_ms"])

    def test_complete_rounds(self):
        import json
        from pathlib import Path

        root = Path(__file__).parent / "results"
        for filename, size, rounds in [("mixed", 8, 5), ("crm", 4, 5),
                                       ("mixed-followup", 5, 5), ("crm-followup", 5, 5),
                                       ("mixed-launchers", 2, 5), ("crm-launchers", 2, 5),
                                       ("mixed-static", 4, 4), ("crm-static", 4, 4),
                                       ("mixed-dirs", 2, 4), ("crm-dirs", 2, 4)]:
            rows = json.loads((root / (filename + ".json")).read_text())["samples"]
            self.assertEqual(len(rows), size * rounds)
            groups = {(row["mode"], row["cache"]) for row in rows}
            self.assertEqual(len(groups), size)
            for i in range(rounds):
                batch = [row for row in rows if row["iteration"] == i]
                self.assertEqual({(r["mode"], r["cache"]) for r in batch}, groups)
            for row in rows:
                self.assertGreater(row["first_ms"], row["tcp_ms"])
                self.assertGreater(row["rss_kib"], 0)
                self.assertTrue(all(v >= 0 for v in row["phases_ms"].values()))


if __name__ == "__main__":
    unittest.main()
