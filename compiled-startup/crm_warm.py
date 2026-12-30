"""Validate clean and warm CRM builds and repeat standalone AOT startup pairs."""
import itertools
import json
import os
from pathlib import Path
import platform
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from crm_launch import command, VERSIONS
from run import digest, measure

STATES = ("clean", "warm", "edited")
GROUPS = ("historical", "clean", "warm")
ROUNDS = 48
TAG = "Multi-vendor CRM via @absolutejs/crm"


def directory(root, group, version):
    if group == "historical":
        return root/group/version
    return root/version/"aot"/group


def schedule():
    # Each six-round block balances group position and binary launch order.
    rng = random.Random(3012)
    for i in range(0, ROUNDS, 6):
        orders = list(itertools.permutations(GROUPS))
        rng.shuffle(orders)
        for offset, order in enumerate(orders):
            for group in order:
                yield i+offset, group, VERSIONS if offset % 2 == 0 else VERSIONS[::-1]


def elapsed(log, phase):
    text = re.sub(r"\x1b\[[0-9;]*m", "", log)
    match = re.search(re.escape(phase)+r"\s+\((?:(\d+)m )?([\d.]+)(ms|s)\)", text)
    if not match:
        raise ValueError(phase)
    minutes, value, unit = match.groups()
    return int(minutes or 0)*60 + float(value)/(1000 if unit == "ms" else 1)


def check_page(args, edited):
    with tempfile.TemporaryDirectory() as cwd:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = dict(os.environ, PORT=str(port), TMPDIR=cwd, HOME=cwd,
                   TELEMETRY_OFF="1", NODE_ENV="production")
        proc = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.DEVNULL)
        try:
            deadline = time.monotonic()+30
            while True:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(.025)
            for route in ("react", "vue", "svelte"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/{route}", timeout=20) as res:
                    html = res.read().decode()
                if TAG not in html or ("Warm edit "+TAG in html) != edited or "<form" not in html:
                    raise ValueError(f"unexpected rendering for {route} using {args[-1]}")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def artifacts(folder, mode, runtime):
    outputs = {}
    if mode == "aot":
        manifest = json.loads((folder/"aot.aot.json").read_text())
        if manifest["runtime"]["sha256"] != runtime:
            raise ValueError("runtime mismatch")
    for kind in (("aot","shared") if mode == "aot" else ("jit",)):
        file = command(folder,kind)[-1]
        checksum = digest(file)
        if mode == "aot":
            record = manifest["standalone" if kind == "aot" else kind]
            if (record["file"],record["sha256"]) != (file.name,checksum):
                raise ValueError("manifest mismatch")
        outputs[kind] = dict(bytes=file.stat().st_size, sha256=checksum)
    return outputs


def inspect_builds(root):
    runtime = digest(Path(shutil.which("bun")))
    result = dict(bun=runtime, kernel=platform.release(), cpus=sorted(os.sched_getaffinity(0)),
                  builds=[], historical={})
    sources = {}
    for version in VERSIONS:
        history = directory(root,"historical",version)
        result["historical"][version] = artifacts(history,"aot",runtime)
        if digest(history/"inputs") != digest(root/"historical/before/inputs"):
            raise ValueError("historical source mismatch")
        for mode in ("aot","jit"):
            for state in STATES:
                folder = root/version/mode/state
                files = artifacts(folder,mode,runtime)
                source = digest(folder/"inputs")
                if sources.setdefault(state,source) != source:
                    raise ValueError("source inputs changed across variants")
                seconds, peak, user, system = (folder/"cost").read_text().split()
                log = (folder/"log").read_text()
                phase = ("Compiling experimental AOT standalone and shared program"
                         if mode == "aot" else "Compiling standalone executable (JIT)")
                for kind in files:
                    check_page(command(folder,kind), state == "edited")
                result["builds"].append(dict(version=version,mode=mode,state=state,
                    source=source,seconds=float(seconds),peak_kib=int(peak),
                    cpu_seconds=round(float(user)+float(system),2),artifacts=files,
                    assets_seconds=elapsed(log,"Building assets"),
                    compile_seconds=elapsed(log,phase)))
    if sources["clean"] != sources["warm"] or sources["edited"] == sources["warm"]:
        raise ValueError("incorrect edit")
    return result


def main():
    root = Path(sys.argv[1]).resolve()
    data = inspect_builds(root)
    samples = []
    for iteration, group, order in schedule():
        for version in order:
            args = command(directory(root, group, version),"aot")
            with tempfile.TemporaryDirectory() as cwd:
                row = measure("crm","aot",args,cwd)
                samples.append(dict(iteration=iteration,group=group,version=version,
                                    **{k:v for k,v in row.items() if k not in ("mode","phases_ms")}))
    print(json.dumps(dict(data,samples=samples),indent=2))


if __name__ == "__main__":
    main()
