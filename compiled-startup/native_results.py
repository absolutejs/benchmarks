"""Strip environment and paths from successful native-reuse.sh observations."""
import json
from pathlib import Path
import sys

from run import digest


def collect(root):
    builds = {}
    for name in ("initial", "repeat", "native", "page", "timed", "timed-repeat"):
        log = (root/f"{name}.log").read_text()
        hit = "Reusing verified AOT pair" in log
        if hit != (name == "repeat") or "(2 pages," not in log:
            raise ValueError("unexpected reuse or page count")
        hashes = {Path(path).name: sha for sha, path in
                  (line.split() for line in (root/f"{name}.sha").read_text().splitlines())}
        if set(hashes) != {"aot", "aot.aot", "aot.aot.json", "aot.aot.receipt.sig"}:
            raise ValueError("incomplete pair")
        seconds, peak = (root/f"{name}.cost").read_text().split()
        builds[name] = dict(seconds=float(seconds), peak_kib=int(peak), reused=hit, sha256=hashes)
    validate(builds)
    return builds


def validate(builds):
    for src, dst in (("initial", "repeat"), ("repeat", "native"), ("native", "page"), ("page", "timed"), ("timed", "timed-repeat")):
        hit = dst == "repeat"
        for file, value in builds[src]["sha256"].items():
            if hit != (value == builds[dst]["sha256"][file]):
                raise ValueError(f"unexpected {dst} digest for {file}")


if __name__ == "__main__":
    print(json.dumps(dict(package_sha256=digest(Path(sys.argv[2])),
                          builds=collect(Path(sys.argv[1]))), indent=2))
