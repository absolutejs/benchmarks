"""Collect timings and content digests after crm-reuse.sh succeeds."""
import json
from pathlib import Path
import sys

from run import digest


def collect(folder):
    results = {}
    for run in ("initial", "repeat1", "repeat2", "repeat3", "edited"):
        seconds, peak = (folder/f"{run}.cost").read_text().split()
        hit = "Reusing verified AOT pair" in (folder/f"{run}.log").read_text()
        hashes = {Path(name).name: value for value, name in
                  (line.split() for line in (folder/f"{run}.sha").read_text().splitlines())}
        if set(hashes) != {"aot", "aot.aot", "aot.aot.json", "aot.aot.receipt.sig"}:
            raise ValueError("missing output")
        if hit != run.startswith("repeat"):
            raise ValueError("unexpected reuse")
        if run != "initial":
            for name, value in hashes.items():
                if (value == results["initial"]["sha256"][name]) != hit:
                    raise ValueError(f"unexpected digest for {name}")
        results[run] = dict(seconds=float(seconds), peak_kib=int(peak), reused=hit, sha256=hashes)
    return results


if __name__ == "__main__":
    print(json.dumps(dict(package_sha256=digest(Path(sys.argv[2])),
                          builds=collect(Path(sys.argv[1]))), indent=2))
