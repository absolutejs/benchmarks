import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crm_reuse import collect


class ReuseResults(unittest.TestCase):
    def test_collect_and_reject_stale_output(self):
        builds = json.loads((Path(__file__).parent/"results/crm-reuse.json").read_text())["builds"]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, build in builds.items():
                (root/f"{name}.cost").write_text(f"{build['seconds']} {build['peak_kib']}")
                (root/f"{name}.log").write_text("Reusing verified AOT pair" if build["reused"] else "")
                (root/f"{name}.sha").write_text("".join(
                    f"{value}  ../after/{file}\n" for file, value in build["sha256"].items()))
            self.assertEqual(collect(root), builds)
            (root/"edited.sha").write_text((root/"initial.sha").read_text())
            with self.assertRaises(ValueError):
                collect(root)
