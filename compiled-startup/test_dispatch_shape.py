import json
from pathlib import Path
import unittest

from dispatch_shape import replace_one
from shape_pairs import BODIES, FACTORIES, MODES, ROUNDS, schedule, summary, validate


class ShapeTests(unittest.TestCase):
    def test_anchors(self):
        for n in (0,2):
            with self.assertRaises(ValueError):
                replace_one("factory()"*n, "factory()", "wrapped()")

    def test_balanced(self):
        for b in BODIES:
            for m in MODES:
                items = [f for _,body,mode,f in schedule() if (body,mode)==(b,m)]
                self.assertEqual(len(items), ROUNDS*2)
                self.assertEqual(items[::2].count("dynamic"), ROUNDS//2)
                for a,c in zip(items[::2],items[1::2],strict=True):
                    self.assertEqual({a,c},set(FACTORIES))

    def test_recording(self):
        path = Path(__file__).parent/"results/dispatch-shape.json"
        data = json.loads(path.read_text())
        self.assertEqual(len(list(summary(data))),16)
        shape = data["rows"][1]["result"]["shape"]
        for key,value in (("slots",{}),("digest","changed"),("routes",0)):
            original = shape[key]
            shape[key] = value
            with self.assertRaises(ValueError):
                validate(data)
            shape[key] = original
        data["rows"].pop()
        with self.assertRaises(ValueError):
            validate(data)
