import unittest
from run import validate, phases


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

    def test_verification(self):
        marks = "ABS_PHASE runtime 3\nABS_PHASE program 18\nABS_PHASE probe 22\nABS_PHASE verified 29"
        self.assertEqual(phases(marks, "verify1"), dict(runtime=15, program=4, probe=7))


class TestRecordedData(unittest.TestCase):
    def test_complete_rounds(self):
        import json
        from pathlib import Path

        root = Path(__file__).parent / "results"
        for filename, size, rounds in [("mixed", 8, 5), ("crm", 4, 5),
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
