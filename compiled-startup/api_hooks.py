"""Compare two builds of the same API, pairing revisions within each runtime."""
import json
import math
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

import api_dispatch
import api_pairs
from crm_load_stats import check_sample
from crm_stats import median_interval
from run import digest

REVISIONS = ("old", "new")
CASES = ("full", "off", "absolute", "crm")
ROUNDS = 6
SECONDS = 2


def schedule():
    for i in range(ROUNDS):
        offset = i % len(CASES)
        for case in CASES[offset:] + CASES[:offset]:
            for mode in api_pairs.MODES[::(-1 if i % 2 else 1)]:
                for revision in REVISIONS[::(-1 if (i + (mode == "jit")) % 2 else 1)]:
                    yield i, case, mode, revision


def artifacts(root):
    return {r: {**api_pairs.artifacts(root/r), "client": digest(root/r/"client"),
                **{"probe-"+m: digest(root/r/("probe-"+m)) for m in api_pairs.MODES}}
            for r in REVISIONS}


def dependencies(root):
    lines = (root/"template/bun.lock").read_text().splitlines()
    other = [line for line in lines if '"@absolutejs/absolute":' not in line]
    if not other or len(lines)-len(other) != 2:
        raise ValueError("unexpected CRM lockfile")
    return other


def run(root):
    if dependencies(root/"old") != dependencies(root/"new"):
        raise ValueError("different CRM dependencies")
    hashes = artifacts(root)
    if hashes["old"]["client"] != hashes["new"]["client"]:
        raise ValueError("different clients")
    rows = []
    for key in schedule():
        _, case, mode, revision = key
        print(*key, file=sys.stderr, flush=True)
        if case in ("full", "off"):
            result = api_dispatch.sample(root/revision, case, mode)
        else:
            with patch.dict(api_pairs.SECONDS, {case: SECONDS}):
                result = api_pairs.sample(root/revision, case, mode)
        rows.append(dict(key=key, result=result))
        (root/"progress.json").write_text(json.dumps(rows))
    if hashes != artifacts(root):
        raise ValueError("changed artifacts")
    return dict(artifacts=hashes, rows=rows)


def metrics(case, p):
    if case in ("full", "off"):
        if (p["n"] != 60000 or p["plugin"] != (case == "full") or
                p["probeDirect"] != "app" or p["probeWrapped"] or p["omissions"]):
            raise ValueError("wrong dispatch probe")
        return dict(cpu=p["cpu_us"], wall=p["wall_us"])
    check_sample(p["all"])
    count = p["all"]["count"]
    if (min(p["server_cpu_ms"], p["client_cpu_ms"]) <= 0 or
            p["routes"] != {api_pairs.WORK["api"][1][0]: p["all"]} or
            not SECONDS <= p["seconds"] < SECONDS+5 or
            not math.isclose(count/p["seconds"], p["rps"])):
        raise ValueError("invalid workload")
    return dict(rps=p["rps"], cpu=1000*p["server_cpu_ms"]/count,
                p95=p["all"]["p95_us"], peak_mib=p["end"]["peak"]/1024,
                anon_mib=p["end"]["anon"]/1024)


def summarize(data):
    hashes = data["artifacts"]
    if hashes["old"]["client"] != hashes["new"]["client"]:
        raise ValueError("different clients")
    for case in ("crm", "absolute", "probe"):
        for mode in api_pairs.MODES:
            name = case+"-"+mode
            if hashes["old"][name] == hashes["new"][name]:
                raise ValueError("identical binaries")
    if [tuple(r["key"]) for r in data["rows"]] != list(schedule()):
        raise ValueError("incomplete or reordered comparison")
    rows = {tuple(r["key"]): metrics(r["key"][1], r["result"]) for r in data["rows"]}
    for case in CASES:
        for mode in api_pairs.MODES:
            for field in rows[0, case, mode, "old"]:
                before, after = [[rows[i, case, mode, rev][field] for i in range(ROUNDS)]
                                 for rev in REVISIONS]
                delta = [100*(b/a-1) for a,b in zip(before, after, strict=True)]
                yield (case, mode, field, median(before), median(after),
                       median(delta), *median_interval(delta))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = run(Path(sys.argv[1]).resolve())
        list(summarize(data))
        print(json.dumps(data, indent=2))
    else:
        path = Path(__file__).parent/"results/api-hooks.json"
        for line in summarize(json.loads(path.read_text())):
            print(*line[:3], *(round(n, 2) for n in line[3:]))
