"""Linux per-server RSS high-water marks during first CRM traffic."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import os
import socket
import statistics
import subprocess
import tempfile
import http.client
import json
from pathlib import Path
import random
import sys
import threading
import time

from crm_load import command, fields, stop
from run import digest, validate

API = "/api/recent-contacts"
PAGES = ("/html", "/htmx")
WORK = {"single": PAGES, "stored": PAGES * 4,
        "mixed": (*PAGES, "/react", "/vue", "/svelte", "/angular", API, API)}
MODES = {"jit": "jit", "aot": "after1", "shared": "shared"}
ROUNDS = 6


def check(path, status, body):
    if path == API:
        return validate("crm", status, body)
    if status != 200 or not all(marker in body for marker in (b"Lead capture form", b"<form", b"</html>")):
        raise ValueError((path, status, body[:120]))
    if path in PAGES and (">AbsoluteJS CRM Example — " + path[1:].upper() + "<").encode() not in body:
        raise ValueError("wrong static page")


def measure(pid):
    status = fields(Path(f"/proc/{pid}/status"))
    return [status[k] for k in ("VmHWM", "VmRSS", "RssAnon", "RssFile")]


def request(conn, path, barrier):
    if barrier:
        barrier.wait(timeout=15)
    start = time.perf_counter_ns()
    conn.request("GET", path)
    response = conn.getresponse()
    body = response.read()
    end = time.perf_counter_ns()
    check(path, response.status, body)
    return start, end


@contextlib.contextmanager
def launch(root, mode, result, logs=None, runtime_tmp=None, stack_probe=False, *, heap_gc=None):
    with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryFile() as log:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(HOME=cwd, TMPDIR=runtime_tmp or cwd, PORT=str(port), NODE_ENV="production",
                   TELEMETRY_OFF="1", ABSOLUTE_ASSET_ARCHIVE_DIR=str(Path(cwd)/"assets"))
        if heap_gc:
            env["CRM_HEAP_GC"] = heap_gc
        if stack_probe:
            env["CRM_MAP_STACK"] = "1"
        if mode in ("auto", "sync"):
            env["CRM_PROBE_GC"] = mode
            cmd = [root/"probe/site"]
        else:
            cmd = command(root, MODES[mode])
        proc = subprocess.Popen(["taskset", "-c", "0,2", *cmd],
                                cwd=cwd, env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic()+20
            while True:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(.001)
            yield proc.pid, port
            if proc.poll() is not None:
                raise ValueError("premature server exit")
            proc.terminate()
            deadline = time.monotonic()+8
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    result["peak_kib"] = usage.ru_maxrss
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError("server did not stop")
                time.sleep(.005)
            if proc.returncode not in (0, -15, 143):
                raise ValueError(proc.returncode)
        finally:
            stop(proc)
            log.seek(0)
            output = log.read()
            if logs is not None:
                logs.append(output)
            if mode in ("auto", "sync"):
                if output.count(b"crm-first-policy=") != 1 or f"crm-first-policy={mode}".encode() not in output:
                    raise ValueError(output[-600:])
            if any(marker in output for marker in (b"[elysia-aot]", b"Client asset retention unavailable",
                                                   b"Unhandled rejection", b"Failed to load")):
                raise ValueError(output[-600:])


def sample(root, mode, work, offset):
    paths = WORK[work]
    n = 1 if work == "single" else len(paths)
    paths = paths[offset:] + paths[:offset]
    result = {}
    with launch(root, mode, result) as (pid, port), ThreadPoolExecutor(n) as pool:
        clients = [http.client.HTTPConnection("127.0.0.1", port, timeout=20) for _ in range(n)]
        try:
            for client in clients:
                client.connect()
            memory = {"ready": measure(pid)}
            durations = []
            for wave in range(512 // n):
                if n == 1:
                    responses = [request(clients[0], paths[wave % 2], None)]
                else:
                    barrier = threading.Barrier(n)
                    tasks = [pool.submit(request, client, path, barrier)
                             for client, path in zip(clients, paths)]
                    responses = [task.result() for task in tasks]
                begin = min(a for a,b in responses)
                durations.append(max(b for a,b in responses)-begin)
                if wave == 0:
                    first = [[a-begin, b-begin] for a,b in responses]
                    memory["first"] = measure(pid)
                count = (wave+1)*n
                if count in (96, 256, 512):
                    memory[str(count)] = measure(pid)
        finally:
            for client in clients:
                client.close()
        time.sleep(.5)
        memory["idle"] = measure(pid)
        result.update(first=first, memory=memory, warm_ns=statistics.median(durations[-(128//n):]))
    return result


def artifacts(root):
    manifest = json.loads((root/"after1/site.aot.json").read_text())
    ids = {mode: digest(command(root, value)[-1]) for mode, value in MODES.items()}
    ids["runtime"] = digest(command(root, "shared")[0])
    for mode, key in (("aot", "standalone"), ("shared", "shared"), ("runtime", "runtime")):
        if ids[mode] != manifest[key]["sha256"]:
            raise ValueError(key)
    return ids


def run(root, probe=False):
    ids = {"probe": digest(root/"probe/site")} if probe else artifacts(root)
    rng = random.Random(413)
    rows = []
    for i in range(ROUNDS):
        order = ["stored", "mixed"] if probe else list(WORK)
        rng.shuffle(order)
        for work in order:
            modes = ["auto", "sync"] if probe else list(MODES)
            if not probe and i >= 3:
                modes.reverse()
            k = i % len(modes)
            offset = i % len(WORK[work])
            for mode in modes[k:] + modes[:k]:
                data = sample(root, mode, work, offset)
                rows.append(dict(pair=i, work=work, mode=mode, offset=offset, **data))
        print("round", i+1, file=sys.stderr, flush=True)
    return dict(sha256=ids, rows=rows)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve(), "--probe" in sys.argv), indent=2))
