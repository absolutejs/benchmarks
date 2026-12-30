"""Linux first-response phase timings. Only use with trusted local builds."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import tempfile
import time

ROUTES = {"mixed": "/islands/42", "crm": "/api/recent-contacts"}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def validate(workload, status, body):
    if status != 200:
        raise ValueError(f"HTTP {status}")
    if workload == "mixed":
        for framework in ("react", "angular", "svelte", "vue"):
            if (framework + "-42:0").encode() not in body:
                raise ValueError(f"missing {framework}")
    else:
        data = json.loads(body)
        if data.get("contacts") != [] or not isinstance(data.get("cursorAt"), int):
            raise ValueError("invalid CRM response")


def phases(log, mode):
    marks = {k: float(v) for k, v in re.findall(r"ABS_PHASE (\w+) ([\d.]+)", log)}
    if mode in ("profile", "directory"):
        match = re.search(r"create static plugin: ([\d.]+)(ms|s)", log)
        if not match:
            raise ValueError("missing static plugin timing")
        return dict(extract=marks["import"] - marks["extract"],
                    server_import=marks["loaded"] - marks["import"],
                    static_subset=float(match[1]) * (1000 if match[2] == "s" else 1))
    if mode.startswith("verify"):
        return dict(runtime=marks["program"] - marks["runtime"],
                    program=marks["probe"] - marks["program"],
                    probe=marks["verified"] - marks["probe"])
    return {}


def measure(workload, mode, command, cwd, parse_phases=phases):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = dict(os.environ, PORT=str(port), TMPDIR=cwd, HOME=cwd,
               ABSOLUTE_STARTUP_TIMINGS="1", TELEMETRY_OFF="1", NODE_ENV="production")
    with tempfile.TemporaryFile() as log:
        start = time.perf_counter_ns()
        proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=log)
        try:
            while True:
                client = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
                try:
                    client.connect()
                    break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.perf_counter_ns()-start > 15e9:
                        raise
                    time.sleep(.001)
            ready = time.perf_counter_ns()
            client.request("GET", ROUTES[workload])
            response = client.getresponse()
            body = response.read()
            end = time.perf_counter_ns()
            client.close()
            validate(workload, response.status, body)
            time.sleep(.2)
            status = Path(f"/proc/{proc.pid}/status").read_text()
            rss = int(re.search(r"VmRSS:\s+(\d+)", status)[1])
            peak = int(re.search(r"VmHWM:\s+(\d+)", status)[1])
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        log.seek(0)
        detail = parse_phases(log.read().decode(errors="replace"), mode)
    return dict(mode=mode, tcp_ms=(ready-start)/1e6, first_ms=(end-start)/1e6,
                rss_kib=rss, peak_rss_kib=peak, phases_ms=detail)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workload", choices=ROUTES)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--launcher", type=Path, action="append", default=[])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--directories", action="store_true")
    args = parser.parse_args()
    root = args.directory.resolve()
    bun = Path(shutil.which("bun")).resolve()
    commands = ({"profile": [root/"profile"], "directory": [root/"directory"]}
                if args.directories else {"jit": [root/"jit"], "profile": [root/"profile"]})
    if args.launcher:
        manifest = root/"aot.aot.json"
        commands.update(aot=[root/"aot"], shared=[bun, "--aot-program-file", root/"aot.aot"])
        for i, cli in enumerate(args.launcher):
            commands[f"verify{i}"] = [bun, cli.resolve(), "run-aot", "--manifest",
                                      manifest, "--sha256", digest(manifest), "--runtime", bun]
    if not commands or args.runs < 1:
        parser.error("need a workload and at least one run")
    files = {f.name: digest(f) for f in [bun, *root.iterdir()] if f.is_file()}
    samples = []
    order = list(commands)
    for iteration in range(args.runs):
        for mode in order:
            with tempfile.TemporaryDirectory() as cwd:
                reuse = not args.directories and mode in ("profile", "jit")
                for cache in (["fresh", "restart"] if reuse else ["fresh"]):
                    result = measure(args.workload, mode, commands[mode], cwd)
                    if reuse and not list(Path(cwd).glob("absolutejs-compiled-runtime-*/.ready")):
                        raise ValueError("missing runtime marker")
                    samples.append(dict(result, cache=cache, iteration=iteration))
        order = order[1:] + order[:1]
    print(json.dumps(dict(workload=args.workload, kernel=platform.release(),
                          cpus=sorted(os.sched_getaffinity(0)), sha256=files, samples=samples), indent=2))


if __name__ == "__main__":
    main()
