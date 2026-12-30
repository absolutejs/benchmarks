import copy
import json
from pathlib import Path
import unittest

from api_pairs import LAYERS, MODES, ROUNDS, name, order
from api_stats import paired, summarize, validate


class ApiPairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((Path(__file__).parent/"results/api-pairs.json").read_text())

    def test_balanced(self):
        sequence = list(order())
        for layer in LAYERS:
            calls = [(i,m) for i,l,m in sequence if l == layer]
            self.assertEqual(len(calls), ROUNDS*2)
            self.assertEqual(sum(m == "jit" for i,m in calls[::2]), ROUNDS//2)
            for i in range(ROUNDS):
                self.assertCountEqual([m for j,m in calls if j == i], MODES)
        for m in MODES:
            self.assertEqual(name("wrapper", m), name("absolute", m))
        self.assertEqual(set(summarize(self.data)), set(LAYERS))

    def test_invalid_runs(self):
        for fault in ("count", "rps", "binary", "missing", "repeated"):
            data = copy.deepcopy(self.data)
            sample = data["rows"][0]["phase"]
            if fault == "count":
                sample["all"]["count"] += 10
            elif fault == "rps":
                sample["rps"] = -1
            elif fault == "binary":
                del data["artifacts"]["raw-jit"]
            elif fault == "missing":
                data["rows"].pop()
            else:
                data["rows"][0] = data["rows"][1]
            with self.assertRaises(ValueError, msg=fault):
                validate(data)

    def test_direction_and_scale(self):
        baseline = [10*(i+1) for i in range(ROUNDS)]
        variant = [v*(1.5 if i % 2 else .5) for i,v in enumerate(baseline)]
        report = paired(baseline, variant)
        self.assertEqual(report["pct"], 0)
        self.assertEqual(report["positive"], ROUNDS//2)
        self.assertEqual(report["by_order"], [-50, 50])
        with self.assertRaises(ValueError):
            paired(baseline, variant[:-1])

class ApiDispatch(unittest.TestCase):
    def test_diagnostic_paths(self):
        import api_dispatch as probe
        result = json.loads((Path(__file__).parent/"results/api-dispatch.json").read_text())
        self.assertEqual(len(list(probe.summarize(result))), 2*len(probe.CASES))
        for row in result["rows"]:
            self.assertEqual(row["n"], 60000)
            self.assertGreater(row["cpu_us"], 0)
            self.assertGreater(row["wall_us"], 0)
            case = row["case"]
            self.assertEqual(row["plugin"], case not in ("handler", "routes", "off", "wrapped-off"))
            self.assertEqual(row["probeWrapped"], case in ("wrapped", "wrapped-off"))
            self.assertEqual(row["omissions"], int(case in
                ("request-context", "cache-tags", "form-action-runtime")))
            self.assertEqual(row["probeDirect"], case if case in ("handler", "routes") else "app")
        pilot = json.loads((Path(__file__).parent/"results/api-dispatch-pilot.json").read_text())
        self.assertEqual(len(list(probe.summarize(pilot))), 2*len(probe.CASES))
        self.assertTrue(all(row["n"] == 12000 for row in pilot["rows"]))
        result["rows"].pop()
        with self.assertRaises(ValueError):
            list(probe.summarize(result))
