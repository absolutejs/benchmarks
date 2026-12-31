"""Check extracted dependency files against the diagnostic build tree."""
from pathlib import Path
import json
import sys
import tempfile

from crm_init import profile
from run import digest


def files(root):
    return {file.relative_to(root): file for file in root.rglob("*") if file.is_file()}


def compare(source, deployed):
    inputs, outputs = files(source), files(deployed)
    if not inputs or inputs.keys() != outputs.keys():
        raise ValueError("dependency paths differ")
    counts = {}
    for name, path in inputs.items():
        if digest(path) != digest(outputs[name]):
            raise ValueError(name)
        bucket = counts.setdefault(name.suffix or "(none)", [0, 0])
        bucket[0] += 1
        bucket[1] += path.stat().st_size
    return counts


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        profile(root, "jit", ["/html"], tmp, True)
        deployed, = Path(tmp).glob("absolutejs-compiled-runtime-*/node_modules")
        counts = compare(root/"jit/tree/dist/node_modules", deployed)
        print(json.dumps(dict(jit=digest(root/"jit/site"), files=counts), sort_keys=True, indent=2))
