import json
from pathlib import Path
import tempfile
import unittest
from map_archive import build, verify
from private_maps_stats import pairs


def data(name):
    return json.loads((Path(__file__).parent/"results"/(name+".json")).read_text())


class PrivateMaps(unittest.TestCase):
    def test_archive_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root/"tree"
            tree.mkdir()
            binary, archive = root/"site", root/"maps.zip"
            binary.write_bytes(b"one")
            (tree/"asset.map").write_bytes(b"ordinary map")
            (tree/"x.js.map").write_text('{"version":3,"sources":[],"mappings":""}')
            sha = build(tree, binary, archive)
            self.assertEqual(list(verify(archive, sha, binary)), ["x.js.map"])
            binary.write_bytes(b"two")
            with self.assertRaisesRegex(ValueError, "executable"):
                verify(archive, sha, binary)
            binary.write_bytes(b"one")
            archive.write_bytes(archive.read_bytes()+b"change")
            with self.assertRaisesRegex(ValueError, "archive"):
                verify(archive, sha, binary)

    def test_matching_results(self):
        run = data("private-maps")
        compat = data("map-compat")
        proof = data("map-checks")
        for key in ("full", "private"):
            self.assertEqual(run["sha256"][key], compat[key])
        self.assertEqual(proof["binary"], compat["private"])
        self.assertEqual(proof["offline"], compat["full_node"])
        self.assertEqual(proof["offline"], compat["restored_node"])
        self.assertEqual(proof["full"], proof["restored"])
        self.assertEqual(proof["private"], compat["private_node"])
        for cold in (True, False):
            self.assertEqual(len(pairs(run, cold)), 8)
        run["rows"].pop()
        with self.assertRaises(ValueError):
            pairs(run, False)
