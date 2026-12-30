"""Attribute first-response RSS to Linux mappings in the standalone executable."""
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

from crm_load import BUILDS, PAIRS, api, server
from run import digest


def payload_offset(binary):
    table = subprocess.check_output(["readelf", "-SW", binary], text=True)
    match = re.search(r"\]\s+\.bun\s+PROGBITS\s+\w+\s+([\da-f]+)\s+", table)
    if not match:
        raise ValueError("missing .bun section")
    return int(match[1], 16)


def mappings(text, exe, boundary):
    result = dict(runtime_code=0, runtime_data=0, payload_code=0, payload_data=0)
    selected = None
    for line in text.splitlines():
        if re.match(r"^[\da-f]+-", line):
            selected = None
            if line.endswith(" "+str(exe)):
                addr, flags, offset = line.split()[:3]
                offset = int(offset, 16)
                low, high = [int(x, 16) for x in addr.split("-")]
                if offset < boundary < offset + high-low:
                    raise ValueError("mapping spans payload boundary")
                selected = ("payload" if offset >= boundary else "runtime")+(
                    "_code" if "x" in flags else "_data")
        elif selected and line.startswith("Rss:"):
            result[selected] += int(line.split()[1])
    if not all(result.values()):
        raise ValueError("unexpected executable layout")
    return result


def collect(root):
    offsets = {name: payload_offset(root/name/"site") for name in BUILDS}
    hashes = {name: digest(root/name/"site") for name in BUILDS}
    rows = []
    for i in range(PAIRS):
        for name in BUILDS[::(-1 if i % 2 else 1)]:
            with server(root, name) as (pid, port):
                api(port)
                text = Path(f"/proc/{pid}/smaps").read_text()
                values = mappings(text, root/name/"site", offsets[name])
                rows.append(dict(round=i, mode=name, **values))
    return dict(artifacts=hashes, offsets=offsets, rows=rows)


def summarize(data):
    rows = data["rows"]
    for copy in ("1", "2"):
        for metric in ("runtime_code", "runtime_data", "payload_code", "payload_data"):
            groups = [[r[metric] for r in rows if r["mode"] == v+copy] for v in ("before", "after")]
            a, b = groups
            if len(a) != PAIRS or len(b) != PAIRS:
                raise ValueError("missing pair")
            yield copy, metric, median(a), median(b), median(y-x for x, y in zip(a, b, strict=True))


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(collect(Path(sys.argv[1]).resolve()), indent=2))
    else:
        result = Path(__file__).parent/"results/crm-mappings.json"
        for row in summarize(json.loads(result.read_text())):
            print(*row)
