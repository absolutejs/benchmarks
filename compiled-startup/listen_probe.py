"""Measure the successful socket calls inside trusted local Linux CRM builds."""
import http.client
import json
import os
from pathlib import Path
import random
import re
import subprocess
import socket
import sys
import tempfile
import time

from run import digest, validate

BUILDS = ("before1","after1","before2","after2")
ROUNDS = 40


def measure(binary, probe, archive=None, *, memory=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryFile() as log:
        env = dict(os.environ,LD_PRELOAD=str(probe),TMPDIR=home,HOME=home,
                   PORT=str(port),NODE_ENV="production",TELEMETRY_OFF="1")
        env.pop("ABSOLUTE_ASSET_ARCHIVE_DIR",None)
        if archive is not None:
            env["ABSOLUTE_ASSET_ARCHIVE_DIR"] = str(archive)
        start = time.monotonic_ns()
        proc = subprocess.Popen([binary],cwd=home,env=env,stdout=log,stderr=log)
        try:
            while True:
                client = http.client.HTTPConnection("127.0.0.1",port,timeout=15)
                try:
                    client.connect()
                    break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.monotonic_ns()-start > 15e9:
                        raise
                    time.sleep(.001)
            connected = time.monotonic_ns()
            client.request("GET","/api/recent-contacts")
            response = client.getresponse()
            body = response.read()
            end = time.monotonic_ns()
            if memory:
                status = Path(f"/proc/{proc.pid}/status").read_text()
                peak = int(re.search(r"^VmHWM:\s+(\d+) kB", status, re.M)[1])
            client.close()
            validate("crm",response.status,body)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        log.seek(0)
        marks, = re.findall(rb"^CRM_PHASE (\d+) (\d+) (\d+)$",log.read(),re.M)
        loaded,bound,listening = map(int,marks)
        if not start < loaded < bound <= listening <= end:
            raise ValueError("invalid phase order")
        sample = dict(zip(["load","bind","listen","connect","first"],
                        [(t-start)/1e6 for t in (loaded,bound,listening,connected,end)]))
        if memory:
            sample["peak_kib"] = peak
        return sample


def main():
    root = Path(sys.argv[1]).resolve()
    probe = root/"probe.so"
    hashes = {}
    for name in BUILDS:
        folder = root/name
        hashes[name] = digest(folder/"site")
        if json.loads((folder/"site.aot.json").read_text())["standalone"]["sha256"] != hashes[name]:
            raise ValueError(name)
    samples = []
    archives = {}
    if sys.argv[2:] == ["--retained"]:
        for name in BUILDS:
            archive = root/("archive-"+name)
            archive.mkdir()
            measure(root/name/"site",probe,archive)
            if not list(archive.glob("*/graph.json")):
                raise ValueError("missing retained graph")
            archives[name] = archive
    elif sys.argv[2:]:
        raise ValueError("unknown argument")
    rng = random.Random(30)
    for i in range(ROUNDS):
        order = ["1","2"]
        rng.shuffle(order)
        for copy in order:
            for variant in (("before","after") if i%2 == 0 else ("after","before")):
                name = variant+copy
                samples.append(dict(round=i,build=name,**measure(root/name/"site",probe,archives.get(name))))
    print(json.dumps(dict(artifacts=hashes,samples=samples),indent=2))


if __name__ == "__main__":
    main()
