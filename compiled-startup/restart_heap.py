"""Compare JSC and mimalloc counters in paired CRM restart processes."""
import json
from pathlib import Path
from statistics import median
import sys
import tempfile

from crm_init import profile
from first_burst import WORK
from restart_rss import marker, wave
from signed_maps import VARIANTS, builds

STAGES = ("ready", "start", "materialized", "loaded", "dispatch", "end", "idle")
MODES = ("auto", "sync")
COUNT = 2


def parse(log):
    samples = [json.loads(line.removeprefix("CRM_HEAP ")) for line in log.decode().splitlines()
               if line.startswith("CRM_HEAP ")]
    if [s["stage"] for s in samples] != list(STAGES):
        raise ValueError([s["stage"] for s in samples])
    return {s.pop("stage"): s for s in samples}


def run(root):
    artifacts = list(builds(root, COUNT))
    paths = WORK["mixed"]
    rows = []
    for build in range(COUNT):
        with tempfile.TemporaryDirectory() as work:
            stamps = {}
            for variant in VARIANTS:
                tmp = Path(work)/variant
                tmp.mkdir()
                profile(root/str(build)/variant, "jit", paths, str(tmp), True, instrumented=False)
                stamps[variant] = marker(tmp)
            for offset in range(len(paths)):
                modes = MODES[::-1] if (build+offset)%2 else MODES
                for mode in modes:
                    order = VARIANTS[::-1] if (build+offset//2+(mode=="sync"))%2 else VARIANTS
                    for variant in order:
                        tmp = Path(work)/variant
                        logs = []
                        row = wave(root/str(build)/variant, str(tmp), paths[offset:]+paths[:offset],
                                   logs=logs, heap_gc=mode)
                        if marker(tmp) != stamps[variant]:
                            raise ValueError("runtime replaced")
                        rows.append(dict(pair=build*len(paths)+offset, mode=mode, variant=variant,
                                         counters=parse(logs[0]), **row))
                print("completed", build, offset, file=sys.stderr, flush=True)
    return dict(builds=artifacts, rows=rows)


def values(row):
    fields = dict(peak=row["peak_kib"]/1024, anon=row["high"]["anon"]/1024,
                  wave=row["client_ns"]/1e6)
    counters = row["counters"]
    fields["load_to_dispatch_ms"] = (counters["dispatch"]["ns"]-counters["loaded"]["ns"])/1e6
    for stage, sample in counters.items():
        for k,v in sample.items():
            if k != "ns":
                fields[stage+"."+k] = v if k=="objectCount" else v/2**20
    return fields


def report(data):
    groups = {(m,v): {} for m in MODES for v in VARIANTS}
    for row in data["rows"]:
        groups[row["mode"],row["variant"]][row["pair"]] = values(row)
    print("full private full-sync private-sync / private minus full (auto, sync), sync minus auto (full, private)")
    a,b,c,d = groups.values()
    for k in a[0]:
        med = [median(r[k] for r in group.values()) for group in groups.values()]
        delta = [median(y[i][k]-x[i][k] for i in x) for x,y in ((a,b),(c,d),(a,c),(b,d))]
        print(k, *(round(v,2) for v in med+delta))
        if k in ("peak","wave"):
            print("private sync lower", sum(d[i][k] < b[i][k] for i in b), "of", len(b))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    if path.is_dir():
        print(json.dumps(run(path), indent=2))
    else:
        report(json.loads(path.read_text()))
