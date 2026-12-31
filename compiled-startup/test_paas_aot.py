import json
from pathlib import Path
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from paas_aot import encode, PROJECT, REV


class PaasAot(unittest.TestCase):
    def test_local_signatures(self):
        data = json.loads((Path(__file__).parent/"results/paas-aot.json").read_text())
        self.assertEqual(data["revision"],REV)
        for mode in ("standalone","shared"):
            row = data["results"][mode]
            key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(row["fixture_public_key"]))
            for name in ("blue","green"):
                record = row["releases"][name]
                self.assertEqual((record["mode"],record["release"],record["project"]),
                                 (mode,name,PROJECT))
                signature = bytes.fromhex(row["signatures"][name])
                key.verify(signature,encode(record))
                with self.assertRaises(InvalidSignature):
                    key.verify(signature,encode(dict(record,manifest="0"*64)))
            self.assertNotEqual(row["releases"]["blue"]["manifest"],
                                row["releases"]["green"]["manifest"])

    def test_coverage(self):
        data = json.loads((Path(__file__).parent/"results/paas-aot.json").read_text())
        for row in data["results"].values():
            self.assertEqual(set(row["rejected"]),{"wrong-key","pin-change","cross-release","environment"})
            for step in ("blue","green","manual","promote","survivor","automatic","restored"):
                self.assertEqual(row["checks"][step],8)
            for step in ("cutover","rollback"):
                self.assertEqual(row["checks"][step],48)
            self.assertEqual(sum(row["checks"].values()),156)
