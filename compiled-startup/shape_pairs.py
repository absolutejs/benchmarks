"""Matched Elysia factory and hook-body controls in one binary per Bun mode."""
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

from crm_stats import median_interval
from run import digest

MODES = ("jit", "aot")
FACTORIES = ("dynamic", "embedded")
BODIES = ("full", "empty", "request", "route")
ROUNDS = 8
EXPECTED_SLOTS = {k: ["Function"]*n for k,n in (("request",2), ("bf",1), ("af",1), ("mr",3))}


def schedule():
    for i in range(ROUNDS):
        offset = (i // 2 + 2*(i % 2)) % len(BODIES)
        for bodies in BODIES[offset:] + BODIES[:offset]:
            for mode in MODES[::(-1 if i % 2 else 1)]:
                for factory in FACTORIES[::(-1 if (i//2) % 2 else 1)]:
                    yield i, bodies, mode, factory


def sample(root, bodies, mode, factory):
    controls = root/"controls"
    env = dict(os.environ, ABSOLUTE_COMPILED_RUNTIME="1", NODE_ENV="production",
               ABSOLUTE_CONFIG=str(controls/"dispatch-config.json"),
               ABSOLUTE_BUILD_DIR=str(controls/"dist"), TELEMETRY_OFF="1",
               CRM_PROBE_DIRECT="app", CRM_PROBE_PLUGIN="on", CRM_PROBE_WRAPPED="0",
               SHAPE_BODIES=bodies, SHAPE_FACTORY=factory)
    env.pop("CRM_PROBE_OMIT", None)
    out = subprocess.check_output([root/("shape-"+mode)], cwd=controls, env=env,
                                  timeout=45, text=True)
    line, = [line for line in out.splitlines() if line.startswith("DISPATCH ")]
    return json.loads(line[9:])


def hashes(root):
    return {mode: digest(root/("shape-"+mode)) for mode in MODES}


def run(root):
    before = hashes(root)
    rows = []
    for key in schedule():
        print(*key, file=sys.stderr, flush=True)
        rows.append(dict(key=key, result=sample(root, *key[1:])))
        (root/"progress.json").write_text(json.dumps(rows))
    if hashes(root) != before:
        raise ValueError("binary changed")
    return dict(artifacts=before, rows=rows)


def validate(data):
    if data["artifacts"]["jit"] == data["artifacts"]["aot"]:
        raise ValueError("duplicate binary")
    if [tuple(r["key"]) for r in data["rows"]] != list(schedule()):
        raise ValueError("incomplete or reordered run")
    first = data["rows"][0]["result"]["shape"]
    for row in data["rows"]:
        _, bodies, _, factory = row["key"]
        p = row["result"]
        s = p["shape"]
        if (s["mode"] != bodies or s["embedded"] != (factory == "embedded")
                or s["routes"] != 1 or s["slots"] != EXPECTED_SLOTS
                or len(s["digest"]) != 64 or s["digest"] != first["digest"]
                or p["probeDirect"] != "app" or not p["plugin"] or p["omissions"]
                or p["probeWrapped"] or p["n"] != 60000
                or not all(math.isfinite(p[k]) and p[k] > 0 for k in ("wall_us", "cpu_us"))):
            raise ValueError("invalid observation "+str(row["key"]))


def summary(data, metric="wall_us"):
    validate(data)
    times = {tuple(r["key"]): r["result"][metric] for r in data["rows"]}
    for bodies in BODIES:
        for label in (*FACTORIES, *MODES):
            groups = ([(m,label) for m in MODES] if label in FACTORIES
                      else [(label,f) for f in FACTORIES])
            a,b = [[times[i,bodies,m,f] for i in range(ROUNDS)] for m,f in groups]
            pct = [100*(y/x-1) for x,y in zip(a,b,strict=True)]
            yield bodies, label, median(a), median(b), median(pct), *median_interval(pct)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = run(Path(sys.argv[1]).resolve())
        validate(data)
        print(json.dumps(data, indent=2))
    else:
        path = Path(__file__).parent/"results/dispatch-shape.json"
        for line in summary(json.loads(path.read_text())):
            print(*line[:2], *(round(n, 3) for n in line[2:]))
