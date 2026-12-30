"""Check public routes and runtime package visibility on local JIT builds."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import urlopen


def get(port, path):
    try:
        with urlopen(f"http://127.0.0.1:{port}/{path}", timeout=20) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, error.read()


def check(binary, cwd, optimized):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, HOME=cwd, TMPDIR=cwd, PORT=str(port), NODE_ENV="production",
               TELEMETRY_OFF="1")
    proc = subprocess.Popen([binary], env=env, cwd=cwd, stdout=subprocess.DEVNULL)
    try:
        time.sleep(1)
        routes = ["react", "svelte", "angular", "vue"]
        if binary.name == "crm":
            routes.extend(["htmx", "html", "api/recent-contacts"])
        else:
            routes = [f"{route}/42" for route in routes]
            routes.extend(["islands/42", "opaque.json", "opaque.html"])
        for path in routes:
            status, body = get(port, path)
            if status != 200 or not body:
                raise ValueError((binary, path, status))
        for package in ("vue", "svelte"):
            path = f"node_modules/{package}/package.json"
            if not list(Path(cwd).glob(f"absolutejs-compiled-runtime-*/{path}")):
                raise ValueError(f"missing extracted dependency {package}")
            status, _ = get(port, path)
            print(binary.parent.name, binary.name, path, status)
            if optimized and status != 404:
                raise ValueError(f"expected 404 for {path}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    for name in ("mixed", "crm"):
        for variant in ("profiles", "optimized"):
            with tempfile.TemporaryDirectory() as cwd:
                check(root/variant/name, cwd, variant == "optimized")
