"""Time in-process fetch on diagnostic builds of the minimal AbsoluteJS app."""
import json
import os
from pathlib import Path
import subprocess
import sys
from statistics import median

from api_pairs import MODES, ROUNDS
from api_stats import paired
from run import digest

CASES = ("handler", "routes", "full", "off", "wrapped", "wrapped-off", "request-context", "cache-tags", "form-action-runtime")


def order():
    for i in range(ROUNDS):
        offset = i % len(CASES)
        for case in CASES[offset:]+CASES[:offset]:
            for mode in MODES[::(-1 if i % 2 else 1)]:
                yield i, case, mode


def sample(root, case, mode):
    direct = case if case in ("handler", "routes") else "app"
    plugin = direct == "app" and case not in ("off", "wrapped-off")
    wrapped = case.startswith("wrapped")
    env = dict(os.environ, ABSOLUTE_COMPILED_RUNTIME="1", NODE_ENV="production",
               ABSOLUTE_CONFIG=str(root/"controls/dispatch-config.json"),
               ABSOLUTE_BUILD_DIR=str(root/"controls/dist"), TELEMETRY_OFF="1",
               CRM_PROBE_DIRECT=direct, CRM_PROBE_PLUGIN="on" if plugin else "off", CRM_PROBE_WRAPPED=str(int(wrapped)))
    env.pop("CRM_PROBE_OMIT", None)
    omit = direct == "app" and not wrapped and case not in ("full", "off")
    if omit:
        env["CRM_PROBE_OMIT"] = case
    out = subprocess.check_output([root/("probe-"+mode)], cwd=root/"controls",
                                  env=env, timeout=30, text=True)
    line, = [line for line in out.splitlines() if line.startswith("DISPATCH ")]
    data = json.loads(line.split(" ", 1)[1])
    if data["probeDirect"] != direct or data["omissions"] != int(omit) or data["plugin"] != plugin or data["probeWrapped"] != wrapped:
        raise ValueError("invalid case")
    return data


def run(root):
    hashes = {m: digest(root/("probe-"+m)) for m in MODES}
    rows = []
    for i, case, mode in order():
        print(i, case, mode, file=sys.stderr, flush=True)
        rows.append(dict(round=i, case=case, mode=mode, **sample(root, case, mode)))
    return dict(artifacts=hashes, rows=rows)


def summarize(data):
    rows = data["rows"]
    if [(r["round"], r["case"], r["mode"]) for r in rows] != list(order()):
        raise ValueError("incomplete dispatch comparison")
    for case in CASES:
        for metric in ("cpu_us", "wall_us"):
            a, b = [[r[metric] for r in rows if r["case"] == case and r["mode"] == mode]
                    for mode in MODES]
            yield case, metric, paired(a, b), median(y-x for x,y in zip(a,b,strict=True))


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
    else:
        data = json.loads((Path(__file__).parent/"results/api-dispatch.json").read_text())
        for case, metric, values, delta in summarize(data):
            print(case, metric, *(round(v, 2) for v in (values["jit"], values["aot"],
                  delta, values["pct"], *values["interval"])))
