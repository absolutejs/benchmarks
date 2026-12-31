import json
from pathlib import Path
import tempfile
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from paas_aot import encode, REV
from workload_image import BASE, LIMITS, image_id


class WorkloadImages(unittest.TestCase):
    def test_no_tag_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"shared.id").write_text("local/aot:latest")
            with self.assertRaises(ValueError):
                image_id(folder,"shared")

    def test_drill(self):
        data = json.loads((Path(__file__).parent/"results/workload-image.json").read_text())
        self.assertEqual(data["revision"],REV)
        blue,green = data["layers"]["shared"]
        self.assertEqual(blue[:-1],green[:-1])
        self.assertNotEqual(blue[-1],green[-1])
        self.assertIn("--read-only",LIMITS)
        self.assertIn("--user=1001:1001",LIMITS)
        seen = set()
        for mode in ("shared","standalone"):
            row = data["results"][mode]
            key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(row["fixture_public_key"]))
            for color in ("blue","green"):
                target = row["releases"][color]
                self.assertEqual((target["base"],target["limits"],target["mode"]),(BASE,LIMITS,mode))
                self.assertRegex(target["image"],r"^sha256:[a-f0-9]{64}$")
                seen.add(target["image"])
                signature = bytes.fromhex(row["signatures"][color])
                key.verify(signature,encode(target))
                for changed in (dict(image="sha256:"+"0"*64),dict(limits=[])):
                    with self.assertRaises(InvalidSignature):
                        key.verify(signature,encode(target|changed))
            self.assertEqual(set(row["rejected"]),{"wrong-key","pin-change","environment",
                                                  "cross-release","image-swap"})
            self.assertEqual(sum(row["checks"].values()),157)
            for name in ("green","manual","survivor","automatic","restored"):
                self.assertEqual(row["checks"][name],8)
        self.assertEqual(len(seen),4)
