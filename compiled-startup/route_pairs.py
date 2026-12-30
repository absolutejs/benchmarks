"""Linux CRM standalone comparison of ordinary AOT, captured AOT and JIT."""
from itertools import permutations
import json
from pathlib import Path
from statistics import median
import sys

from api_hooks import dependencies
from crm_load import WORK
from crm_protocol import DURATION, measure, values
from crm_stats import median_interval
from route_replay import replay
from run import digest

BUILDS = {"jit": ("old","jit"), "ordinary": ("old","aot"), "captured": ("new","aot")}
ORDERS = tuple(permutations(BUILDS))


def schedule():
    for i, order in enumerate(ORDERS):
        for case in list(DURATION)[::(-1 if i % 2 else 1)]:
            for name in order:
                yield i, case, name


def inventory(root):
    result = {}
    for name,(rev,mode) in BUILDS.items():
        path = root/rev/("crm-"+mode)
        record = dict(binary=digest(path/"site"), bytes=(path/"site").stat().st_size,
                      source=digest(path/"tree/dist/server.js"))
        if mode == "aot":
            manifest = json.loads((path/"site.aot.json").read_text())
            record["program"] = digest(path/"site.aot")
            record["program_bytes"] = (path/"site.aot").stat().st_size
            if (record["binary"] != manifest["standalone"]["sha256"] or
                    record["program"] != manifest["shared"]["sha256"]):
                raise ValueError("manifest mismatch")
        result[name] = record
    return result


def run(root):
    if dependencies(root/"old") != dependencies(root/"new"):
        raise ValueError("different dependencies")
    for rev in ("old","new"):
        if digest(root/rev/"client") != digest(root/"client"):
            raise ValueError("different client")
    before = inventory(root)
    # api-build.sh archives the tree after compilation. Vue's uncompiled
    # prebundle still resolves page modules via the original build directory.
    original = root/"new/crm"
    original.symlink_to("crm-aot/tree", target_is_directory=True)
    try:
        routes = replay(root/"new/crm-aot/tree")
    finally:
        original.unlink()
    rows = []
    for key in schedule():
        _, case, name = key
        rev, mode = BUILDS[name]
        print(*key, file=sys.stderr, flush=True)
        rows.append(dict(key=key, result=measure(root/rev, case, mode)))
        (root/"progress.json").write_text(json.dumps(rows))
    if inventory(root) != before:
        raise ValueError("changed binaries")
    return dict(artifacts=before, client=digest(root/"client"), replay=routes, rows=rows)


def summary(data):
    if data["replay"] != WORK["api"][1]+WORK["ssr"][1]:
        raise ValueError("missing replay evidence")
    if len({data["artifacts"][k]["binary"] for k in BUILDS}) != len(BUILDS):
        raise ValueError("duplicate binary")
    if [tuple(r["key"]) for r in data["rows"]] != list(schedule()):
        raise ValueError("incomplete run")
    rows = {tuple(r["key"]): values(r["key"][1],r["result"]) for r in data["rows"]}
    for case in DURATION:
        for k in rows[0,case,"jit"]:
            groups = {b: [rows[i,case,b][k] for i in range(len(ORDERS))] for b in BUILDS}
            for baseline in ("ordinary", "jit"):
                a,b = groups[baseline], groups["captured"]
                changes = [100*(y/x-1) for x,y in zip(a,b,strict=True)]
                yield case,k,baseline,median(a),median(b),median(changes),*median_interval(changes)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        data = run(Path(sys.argv[1]).resolve())
        list(summary(data))
        print(json.dumps(data, indent=2))
    else:
        path = Path(__file__).parent/"results/route-pairs.json"
        for row in summary(json.loads(path.read_text())):
            print(*row[:3],*(round(x,2) for x in row[3:]))
