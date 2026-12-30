import json
from pathlib import Path
import tempfile
import unittest

from size_probe import digest, measure, summarize


class SizeProbe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        (root/"tree/dist").mkdir(parents=True)
        (root/"tree/dist/server.js").write_bytes(b"js")
        self.runtime = root/"bun"
        self.runtime.write_bytes(b"runtime")
        manifest = {"runtime": {"sha256": digest(self.runtime)}}
        for key, name in (("standalone", "site"), ("shared", "site.aot")):
            (root/name).write_bytes(name.encode())
            manifest[key] = {"file": name, "sha256": digest(root/name)}
        (root/"site.aot.json").write_text(json.dumps(manifest))

    def test_sizes(self):
        self.assertEqual(measure(self.root, self.runtime),
                         dict(server=2, standalone=4, shared=8))

    def test_wrong_runtime(self):
        with self.assertRaisesRegex(ValueError, "runtime"):
            measure(self.root, self.root/"site")

    def test_changed_artifacts(self):
        for key, name in (("standalone", "site"), ("shared", "site.aot")):
            path = self.root/name
            with self.subTest(key=key):
                path.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, key):
                    measure(self.root, self.runtime)
                path.write_bytes(name.encode())

    def test_summary_omits_source_locations(self):
        report = "trim: blocked by eval: secret path\ntrim: kept a\ntrim: removed b"
        self.assertEqual(summarize(report), dict(kept=1, removed=1, blocked={"eval": 1}))

    def test_missing_explanation(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            summarize("trim: kept a")
