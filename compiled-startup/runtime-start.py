"""Smoke-test absolute start on the same application with a fresh build."""
import http.client
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

from run import validate, ROUTES

site = Path(sys.argv[1]).resolve()
cli = Path("dist/cli/index.js").resolve()
with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
env = dict(os.environ, PORT=str(port), TELEMETRY_OFF="1", ABSOLUTE_BUILD_WORKERS="2")
proc = subprocess.Popen(["bun", cli, "start", "server.ts", "--outdir", "build"],
                        cwd=site, env=env, start_new_session=True)
try:
    limit = time.monotonic()+150
    while True:
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            client.connect()
            break
        except ConnectionRefusedError:
            if proc.poll() is not None or time.monotonic() > limit:
                raise
            time.sleep(.1)
    client.request("GET", ROUTES["mixed"])
    response = client.getresponse()
    validate("mixed", response.status, response.read())
    client.close()
    server = (site/"build/server.js").read_text()
    if "aot/perform-compilation" in server or "vendor/angular-client" in server:
        raise ValueError("build code in started server")
    print("Mixed absolute start passed")
finally:
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
