"""Interleave retained and fresh archive launches on the same Linux CRM pair."""
import json
from pathlib import Path
from statistics import median
import sys
import tempfile

from crm_stats import median_interval
from listen_probe import ROUNDS, measure
from run import digest

BUILDS = ("before1", "after1")
STATES = ("fresh", "retained")


def check_graph(folder):
    manifest, = folder.glob("*/graph.json")
    graph = json.loads(manifest.read_text())
    files = {path: manifest.parent/"files"/path for path in graph["paths"]}
    if len(files) != 53 or sum(f.stat().st_size for f in files.values()) != graph["bytes"]:
        raise ValueError("incomplete CRM archive")
    return {path: digest(file) for path, file in files.items()}


def run(root):
    probe = root/"probe.so"
    artifacts, retained, samples = {}, {}, []
    for name in BUILDS:
        folder = root/name
        artifacts[name] = digest(folder/"site")
        manifest = json.loads((folder/"site.aot.json").read_text())
        if manifest["standalone"]["sha256"] != artifacts[name]:
            raise ValueError("wrong binary")
        archive = root/("retained-"+name)
        archive.mkdir()
        measure(folder/"site", probe, archive)
        retained[name] = check_graph(archive)
    if retained["before1"] != retained["after1"]:
        raise ValueError("browser assets differ")
    for i in range(ROUNDS):
        for state in STATES[::(-1 if i % 2 else 1)]:
            for name in BUILDS[::(-1 if i % 4 >= 2 else 1)]:
                with tempfile.TemporaryDirectory(dir=root) as tmp:
                    archive = Path(tmp) if state == "fresh" else root/("retained-"+name)
                    row = measure(root/name/"site", probe, archive, memory=True)
                    if check_graph(archive) != retained[name]:
                        raise ValueError("archive contents changed")
                    samples.append(dict(build=name, state=state, round=i, **row))
    return dict(artifacts=artifacts, samples=samples)


def summarize(data):
    rows = data["samples"]
    if len(rows) != ROUNDS*4:
        raise ValueError("incomplete run")
    for state in STATES:
        groups = [[r for r in rows if r["state"] == state and r["build"] == name]
                  for name in BUILDS]
        if any([r["round"] for r in g] != list(range(ROUNDS)) for g in groups):
            raise ValueError("unmatched rounds")
        for metric in ("bind", "listen", "first", "peak_kib"):
            a, b = [[r[metric] for r in group] for group in groups]
            delta = [y-x for x, y in zip(a, b, strict=True)]
            yield state, metric, median(a), median(b), median(delta), *median_interval(delta)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
    else:
        result = Path(__file__).parent/"results/archive.json"
        for state, metric, *values in summarize(json.loads(result.read_text())):
            print(state, metric, *(round(v, 3) for v in values))
