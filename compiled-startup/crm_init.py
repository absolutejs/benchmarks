"""Pair extraction and same-build restart, with a new server process each time."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
from pathlib import Path
import re
import sys
import tempfile
import threading

from first_burst import MODES, WORK, artifacts, launch, request

ORDER = "resolve import entry crm routes prepare plugins network registered loaded bound".split()
ROUNDS = 6


def parse(log, width, cold):
    marks = {}
    for label, stamp in re.findall(rb"CRM_INIT (\w+) (\d+)", log):
        marks.setdefault(label.decode(), []).append(int(stamp))
    for name in (*ORDER, "inspect", "policy"):
        if len(marks.get(name, [])) != 1:
            raise ValueError((name, marks))
    for name in ("fetch", "dispatch", "response"):
        if len(marks.get(name, [])) != width:
            raise ValueError((name, marks))
    chain = [min(marks["fetch"]), *(marks[name][0] for name in ORDER),
             min(marks["dispatch"]), marks["inspect"][0], marks["policy"][0], max(marks["response"])]
    if chain != sorted(chain):
        raise ValueError(marks)
    decode = [int(x) for x in re.findall(rb"CRM_INFLATE (\d+)", log)]
    if cold:
        if (len(decode) != 1 or len(marks.get("extract", [])) != 1
                or len(marks.get("written", [])) != 1
                or not chain[1] <= marks["extract"][0] <= marks["written"][0] <= chain[2]):
            raise ValueError(("cold", marks))
    elif decode or "extract" in marks or "written" in marks:
        raise ValueError("unexpected re-extraction")
    return dict(marks=marks, inflate_ns=decode[0] if cold else 0)


def profile(root, mode, paths, tmp, cold, *, instrumented=True, heap_gc=None):
    result, logs = {}, []
    with launch(root, mode, result, logs, tmp, heap_gc=heap_gc) as (_, port), ThreadPoolExecutor(len(paths)) as pool:
        clients = [http.client.HTTPConnection("127.0.0.1", port, timeout=20) for _ in paths]
        try:
            for client in clients:
                client.connect()
            barrier = threading.Barrier(len(paths))
            tasks = [pool.submit(request, c, p, barrier) for c,p in zip(clients, paths)]
            starts, ends = zip(*(task.result() for task in tasks))
            if max(starts) >= min(ends):
                raise ValueError("clients did not overlap")
        finally:
            for client in clients:
                client.close()
    if instrumented:
        result.update(parse(logs[0], len(paths), cold))
    result["client_ns"] = max(ends)-min(starts)
    return result


def inventory(tmp):
    roots = list(Path(tmp).glob("absolutejs-compiled-runtime-*"))
    if len(roots) != 1 or not (roots[0]/".ready").is_file():
        raise ValueError("missing published runtime")
    groups = {}
    for path in roots[0].rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(roots[0]).parts
        key = "app"
        if parts[0] == "node_modules":
            key = "/".join(parts[1:3]) if parts[1].startswith("@") else parts[1]
        values = groups.setdefault(key, [0, 0])
        values[0] += 1
        values[1] += path.stat().st_size
    return groups


def run(root):
    hashes = artifacts(root)
    rows, files = [], {}
    for i in range(ROUNDS):
        modes = list(MODES)
        if i >= 3:
            modes.reverse()
        k = i % 3
        for mode in modes[k:] + modes[:k]:
            for work in (("single", "mixed") if i % 2 == 0 else ("mixed", "single")):
                paths = WORK[work]
                paths = (paths[i % 2],) if work == "single" else paths[i:] + paths[:i]
                with tempfile.TemporaryDirectory() as tmp:
                    for cold in (True, False):
                        data = profile(root, mode, paths, tmp, cold)
                        rows.append(dict(pair=i, mode=mode, work=work, cold=cold, **data))
                    if mode not in files:
                        files[mode] = inventory(tmp)
        print("round", i+1, file=sys.stderr, flush=True)
    return dict(sha256=hashes, files=files, rows=rows)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
