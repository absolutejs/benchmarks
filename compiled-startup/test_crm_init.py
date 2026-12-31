import json
from pathlib import Path
import unittest

from crm_init import ORDER, parse
from crm_init_stats import groups, metrics


def series():
    return json.loads((Path(__file__).parent/"results/crm-init.json").read_text())


class Initialization(unittest.TestCase):
    def test_repeat_rejects_extraction(self):
        labels = ["fetch", "resolve", "extract", "written", *ORDER[1:],
                  "dispatch", "inspect", "policy", "response"]
        log = "".join(f"CRM_INIT {k} {i}\n" for i,k in enumerate(labels)).encode()+b"CRM_INFLATE 0\n"
        parse(log, 1, True)
        with self.assertRaises(ValueError):
            parse(log, 1, False)
        with self.assertRaises(ValueError):
            parse(log, 8, True)
        with self.assertRaises(ValueError):
            parse(log+b"CRM_INIT policy 123\n", 1, True)

    def test_results(self):
        data = series()
        self.assertEqual(len(groups(data)), 12)
        for row in data["rows"]:
            m = metrics(row)
            self.assertLessEqual(m["inflate"], m["extract"])
            self.assertLessEqual(m["extract"], m["setup"])
            self.assertLessEqual(m["policy"], m["dispatch"])
            self.assertLessEqual(m["prepare"], m["application"])
            self.assertEqual(len(row["marks"]["fetch"]), 8 if row["work"] == "mixed" else 1)
            self.assertAlmostEqual(sum(m[k] for k in ("setup", "load", "dependencies", "application",
                                                      "bind", "dispatch", "other")), m["client"])
        data["rows"].pop()
        with self.assertRaises(ValueError):
            groups(data)

    def test_file_inventory(self):
        data = series()
        checks = json.loads((Path(__file__).parent/"results/crm-init-files.json").read_text())
        self.assertEqual(data["sha256"]["jit"], checks["jit"])
        packages = [v for k, v in data["files"]["jit"].items() if k != "app"]
        for i in (0, 1):
            self.assertEqual(sum(v[i] for v in packages), sum(v[i] for v in checks["files"].values()))
