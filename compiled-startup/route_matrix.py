"""Summarize local compatibility checks without publishing logs or binaries."""
import json
from pathlib import Path
import re
import sys

SSR = ("react", "vue", "svelte", "angular")
CASES = (*SSR, "mixed", "markup", "native")
PAIR = ("standalone", "shared")
MIXED = ["islands SSR and interaction passed",
         *(f"{name} SSR and hydration passed" for name in SSR),
         "websocket passed", "progressive SSR passed",
         "addon 200 b6af799203c1934ae1a32ae7c7600607", "wasm 200 42"]


def summarize(root):
    statuses = (root/"statuses").read_text().splitlines()
    if statuses != [name+" 0" for name in CASES]:
        raise ValueError("missing, reordered or failed suites")
    results = {}
    for name in CASES:
        raw = (root/(name+".log")).read_text()
        lines = re.sub(r"\x1b\[[0-9;]*m", "", raw).splitlines()
        if "[elysia-aot]" in raw or "event replay is unavailable" in raw:
            raise ValueError("unexpected runtime warning in "+name)
        if name == "native":
            counts = re.findall(r"^\s*(\d+) expect\(\) calls", raw, re.M)
            if len(counts) != 1 or int(counts[0]) < 64 or not re.search(r"^\s*1 pass$", raw, re.M):
                raise ValueError("native test did not complete")
            results[name] = dict(formats=PAIR, assertions=int(counts[0]))
        elif name == "mixed":
            stages = ("jit", "aot", "aot.aot")
            for stage in stages:
                end = lines.index(stage+" mixed checks passed")
                if not all(lines[:end].count(marker) == 1 for marker in MIXED):
                    raise ValueError("missing mixed check for "+stage)
                lines = lines[end+1:]
            results[name] = dict(formats=("jit",*PAIR), checks=MIXED)
        else:
            if not all(lines.count(f"{name} site{suffix} passed") == 1 for suffix in ("",".aot")):
                raise ValueError("missing format for "+name)
            results[name] = dict(formats=PAIR)
    return results


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
