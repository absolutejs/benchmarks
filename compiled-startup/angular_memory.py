"""Extract only compiler measurements, never raw application traces."""
import hashlib
import json
from pathlib import Path
import sys

PROBES = "base1 gc1 serial1 gcserial1 doublegc1 gc2 base2 doublegc2".split()
BUILDS = "before1 after1 after2 before2 before3 after3".split()
AOT = "compile/angular/aot/perform-compilation"
CLIENT = "vendor/angular-client"
SERVER = "vendor/angular-server"


def vendor_hash(path):
    files = sorted(f for f in path.rglob("*") if f.is_file())
    digest = hashlib.sha256()
    if not any(f.parent == path for f in files) or not any(f.parent == path/"server" for f in files):
        raise ValueError("missing vendor assets")
    for file in files:
        digest.update(file.relative_to(path).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def collect(root, name):
    path = root/name
    if (path/"inputs").read_bytes() != (root/"base1/inputs").read_bytes():
        raise ValueError("different mixed site inputs")
    seconds, peak = (path/"cost").read_text().split()
    steps = []
    for file in (path/"site/.absolutejs/diagnostics").glob("build-*.jsonl"):
        for line in file.read_text().splitlines():
            event = json.loads(line)
            kind = event["event"]
            label = event.get("name")
            if kind == "probe":
                if label not in ("before", "ready", "finished"):
                    raise ValueError("unrecognized probe")
            elif kind not in ("phase-start", "phase-end") or label not in (AOT, CLIENT, SERVER):
                continue
            row = dict(stage=label, event=kind, rss_kib=event["memoryBytes"]["rss"]//1024,
                       peak_kib=event["processLifetimeMaxRssKiB"])
            if kind == "probe":
                row["heap_kib"] = event["heap"]//1024
            steps.append((event["timestamp"], row))
    steps.sort(key=lambda item: item[0])
    return dict(name=name, seconds=float(seconds), peak_kib=int(peak),
                vendor_sha256=vendor_hash(path/"site/build/angular/vendor"),
                steps=[row for _, row in steps])


if __name__ == "__main__":
    rows = [collect(Path(sys.argv[1]), name) for name in PROBES + BUILDS]
    if len({row["vendor_sha256"] for row in rows}) != 1:
        raise ValueError("vendor outputs differ")
    print(json.dumps(rows, indent=2))
