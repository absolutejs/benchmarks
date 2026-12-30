"""Local Linux CRM memory decomposition and closed-loop HTTP load."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from run import digest, validate

MODES = ("jit", "after1", "shared")
BUILDS = ("before1", "after1", "after2", "before2")
WORK = {"api": (6, ["/api/recent-contacts"]),
        "ssr": (12, ["/react", "/vue", "/svelte", "/angular"]),
        "static": (4, ["/html", "/htmx"])}
TICKS = os.sysconf("SC_CLK_TCK")
PAIRS = 8


def command(root, mode):
    if mode == "shared":
        return [Path(shutil.which("bun")).resolve(), "--aot-program-file", root/"after1/site.aot"]
    return [root/mode/"site"]


def artifacts(root):
    hashes = {}
    for mode in (*BUILDS, "jit", "shared"):
        cmd = command(root, mode)
        hashes[mode] = digest(cmd[-1])
        if mode != "jit":
            manifest = json.loads(cmd[-1].with_name("site.aot.json").read_text())
            if hashes[mode] != (manifest["standalone" if mode != "shared" else "shared"]["sha256"]):
                raise ValueError(mode)
            if mode == "shared":
                hashes["runtime"] = digest(cmd[0])
                if hashes["runtime"] != manifest["runtime"]["sha256"]:
                    raise ValueError("runtime")
    return hashes


def fields(file):
    return {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+) kB", file.read_text(), re.M)}


def memory(pid):
    proc = Path("/proc")/str(pid)
    status = fields(proc/"status")
    smaps = fields(proc/"smaps_rollup")
    exe = str((proc/"exe").resolve())
    binary = 0
    current = False
    for line in (proc/"smaps").read_text().splitlines():
        if re.match(r"^[0-9a-f]+-", line):
            current = line.endswith(" "+exe)
        elif current and line.startswith("Rss:"):
            binary += int(line.split()[1])
    return dict(rss=smaps["Rss"], anon=smaps["Anonymous"], pss=smaps["Pss"],
                binary=binary, peak=status["VmHWM"])


def ticks(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return int(fields[11])+int(fields[12])


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@contextlib.contextmanager
def server(root, mode, archive=None):
    with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryFile() as log:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, HOME=cwd, TMPDIR=cwd, PORT=str(port), NODE_ENV="production",
                   TELEMETRY_OFF="1", ABSOLUTE_ASSET_ARCHIVE_DIR=str(archive or Path(cwd)/"assets"))
        proc = subprocess.Popen(["taskset", "-c", "0,2", *command(root, mode)], cwd=cwd,
                                env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic()+20
            while True:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(.002)
            yield proc.pid, port
            if proc.poll() is not None:
                raise ValueError("premature server exit")
        finally:
            stop(proc)
            log.seek(0)
            output = log.read()
            if b"[elysia-aot]" in output:
                raise ValueError("unexpected Elysia route fallback or replay failure")
            if b"Client asset retention unavailable" in output:
                raise ValueError("archive failure")


def api(port):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        client.request("GET", WORK["api"][1][0])
        response = client.getresponse()
        validate("crm", response.status, response.read())
    finally:
        client.close()


def driver(root, pid, port, routes, seconds):
    client = subprocess.Popen(["taskset", "-c", "4,6", root/"client", str(port),
                              f"{seconds}s", *routes], text=True, stdout=subprocess.PIPE,
                              env=dict(os.environ, GOMAXPROCS="2"))
    try:
        if client.stdout.readline().strip() != "MEASURE":
            raise ValueError("client failed during warmup")
        start = ticks(pid), ticks(client.pid)
        loads = []
        deadline = time.monotonic()+seconds+10
        while client.poll() is None:
            if time.monotonic() > deadline:
                raise TimeoutError("load generator")
            loads.append(fields(Path(f"/proc/{pid}/status"))["VmRSS"])
            try:
                last = ticks(client.pid)
            except FileNotFoundError:
                break
            time.sleep(.05)
        if client.wait(timeout=2):
            raise ValueError("invalid client response")
        row = json.load(client.stdout)
        row.update(server_cpu_ms=round(1000*(ticks(pid)-start[0])/TICKS),
                   client_cpu_ms=round(1000*(last-start[1])/TICKS),
                   peak_sample_kib=max(loads), end=memory(pid))
        return row
    finally:
        stop(client)
        client.stdout.close()


def launches(root):
    with tempfile.TemporaryDirectory() as tmp:
        for mode in BUILDS:
            archive = Path(tmp)/mode
            with server(root, mode, archive) as (_, port):
                api(port)
            if not list(archive.glob("*/graph.json")):
                raise ValueError("missing archive")
        for i in range(PAIRS):
            for state in ("fresh", "retained")[::(-1 if i % 2 else 1)]:
                for mode in BUILDS[::(-1 if i % 4 >= 2 else 1)]:
                    archive = Path(tmp)/mode if state == "retained" else None
                    with server(root, mode, archive) as (pid, port):
                        ready = memory(pid)
                        api(port)
                        first = memory(pid)
                        time.sleep(.35)
                        yield dict(round=i, state=state, mode=mode, ready=ready,
                                   first=first, settled=memory(pid))


def order():
    for i in range(len(MODES)):
        for mode in MODES[i:]+MODES[:i]:
            yield i, mode


def load(root, i, mode):
    with server(root, mode) as (pid, port):
        api(port)
        time.sleep(1)
        idle = memory(pid)
        phases = {name: driver(root, pid, port, routes, seconds)
                  for name, (seconds, routes) in WORK.items()}
        start = ticks(pid)
        time.sleep(3)
        cpu = ticks(pid)-start
        return dict(round=i, mode=mode, idle=idle, phases=phases,
                    idle_cpu_ms=round(1000*cpu/TICKS), settled=memory(pid))


def main(root):
    info = root/"measurements"
    info.mkdir(exist_ok=True)
    manifest = info/"artifacts.json"
    hashes = artifacts(root)
    if manifest.exists() and json.loads(manifest.read_text()) != hashes:
        raise ValueError("binaries changed")
    manifest.write_text(json.dumps(hashes))
    path = info/"memory.json"
    if not path.exists():
        print("Profiling launches", file=sys.stderr, flush=True)
        rows = list(launches(root))
        path.write_text(json.dumps(rows))
    runs = []
    for i, mode in order():
        path = info/f"{i}-{mode}.json"
        if not path.exists():
            print("Measuring", i, mode, time.strftime("%T"), file=sys.stderr, flush=True)
            row = load(root, i, mode)
            path.write_text(json.dumps(row))
        runs.append(json.loads(path.read_text()))
    if artifacts(root) != hashes:
        raise ValueError("changed during run")
    print(json.dumps(dict(artifacts=hashes, launches=json.loads((info/"memory.json").read_text()),
                          runs=runs), indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
