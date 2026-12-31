import json
from pathlib import Path
import unittest
from unittest.mock import patch

from clean_host import command


class CleanHost(unittest.TestCase):
    def test_standalone_mounts(self):
        args = command(Path("/build"),"standalone",1234,"",Path("/state"))
        self.assertEqual(args[-3:],["--remount-ro","/","/app/site"])
        self.assertEqual([a for a in args if a.startswith("/build/")],["/build/release/site"])
        self.assertNotIn("/runtime/bun",args)
        self.assertNotIn("--allow-disk-code",args)

    @patch("clean_host.shutil.which", return_value="/tool/bun")
    def test_shared_uses_verified_launcher(self,_):
        args = command(Path("/build"),"shared",1234,"pin",Path("/state"),native=True)
        self.assertIn("run-aot",args)
        self.assertIn("/app/compiled-server.aot",args)
        self.assertIn("/app/compiled-server.aot.json",args)
        self.assertNotIn("/app/site",args)
        self.assertEqual(args[-2:],["--sha256","pin"])

    def test_recorded_matrix(self):
        data = json.loads((Path(__file__).parent/"results/clean-host.json").read_text())
        self.assertEqual(data["crm"]["rejected"],["manifest","program"])
        for name,count in (("native",1),("crm",2)):
            result = data[name]
            self.assertEqual(result["manifest"]["schemaVersion"],2)
            self.assertEqual(result["manifest"]["runtime"]["version"],"1.5.0+absolute.1")
            for mode in ("standalone","shared"):
                stages = result[mode]
                self.assertEqual([r["stage"] for r in stages],["cold","reuse","frozen"])
                for row in stages:
                    self.assertEqual(row["processes"],count)
                    self.assertGreater(min(row["files"],row["assets"],row["bytes"]),0)
