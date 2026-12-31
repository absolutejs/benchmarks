"""Compare one synchronous post-import collection against the default on Linux."""
import json
from pathlib import Path
from statistics import median
import sys
import tempfile

from crm_init import profile
from first_burst import WORK
from restart_rss import marker
from signed_maps import VARIANTS, builds

MODES = ("auto", "sync")
COUNT = 2
ROUNDS = 8


def run(root):
    data = dict(builds=list(builds(root, COUNT)), rows=[])
    paths = WORK["mixed"]
    for i in range(ROUNDS):
        build = i % COUNT
        order = VARIANTS[::-1] if i//2 % 2 else VARIANTS
        for variant in order:
            folder = root/str(build)/variant
            modes = MODES[::-1] if (i+i//4+(variant=="private"))%2 else MODES
            for first in modes:
                with tempfile.TemporaryDirectory() as tmp:
                    other = "sync" if first == "auto" else "auto"
                    for turn,mode in enumerate((first, first, other)):
                        result = profile(folder, "jit", paths[i:]+paths[:i], tmp, turn==0,
                                         instrumented=False, heap_gc=mode)
                        if turn == 0:
                            stamp = marker(tmp)
                        elif marker(tmp) != stamp:
                            raise ValueError("runtime replaced")
                        data["rows"].append(dict(pair=i, variant=variant, first=first,
                                                 turn=turn, mode=mode, **result))
        print("completed", i+1, file=sys.stderr, flush=True)
    return data


def compare(rows, variant, cold, field):
    groups = {}
    for row in rows:
        if row["variant"] != variant or (row["turn"] == 0) != cold:
            continue
        key = (row["pair"], None if cold else row["first"])
        pair = groups.setdefault(key, {})
        if row["mode"] in pair:
            raise ValueError("duplicate arm")
        pair[row["mode"]] = row[field]/(1024 if field=="peak_kib" else 1e6)
    if len(groups) != ROUNDS*(1 if cold else 2) or any(set(p)!=set(MODES) for p in groups.values()):
        raise ValueError("incomplete pairs")
    delta = {k:p["sync"]-p["auto"] for k,p in groups.items()}
    return [median(p[m] for p in groups.values()) for m in MODES], delta


def report(data):
    for variant in VARIANTS:
        for cold in (True,False):
            for field in ("peak_kib", "client_ns"):
                med, delta = compare(data["rows"],variant,cold,field)
                changes = list(delta.values())
                per_build = [median(v for k,v in delta.items() if k[0]%COUNT==i) for i in range(COUNT)]
                order = {r["pair"]:r["mode"] for r in reversed(data["rows"])
                         if r["variant"] == variant and r["turn"] == 0}
                per_order = [median(v for (i,m),v in delta.items()
                                    if (order[i] if cold else m) == mode) for mode in MODES]
                print(variant, "fresh" if cold else "restart", field,
                      *(round(v,2) for v in (*med,median(changes))),
                      "lower",sum(v<0 for v in changes),"of",len(changes),
                      "by build", *map(lambda x:round(x,2),per_build),
                      "auto first / sync first", *(round(x,2) for x in per_order))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    if path.is_dir():
        print(json.dumps(run(path),indent=2))
    else:
        report(json.loads(path.read_text()))
