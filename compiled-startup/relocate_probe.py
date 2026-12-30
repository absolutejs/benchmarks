"""Run one relocated child at a time. Record checks only, never raw responses."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time


def probe(root, mode, case):
    shared = mode.startswith("shared")
    disk = mode.endswith("-disk")
    name = "disk" if disk else "aot"
    with tempfile.TemporaryDirectory(prefix="release space ") as tmp:
        cwd = Path(tmp)
        if shared:
            runtime = str(Path(shutil.which("bun")).resolve())
            cli = Path.cwd() / "dist/cli/index.js"
            program = name + ".aot"
            manifest = program + ".json"
            pins = {file: digest for digest, file in
                    (line.split() for line in (root / "pins").read_text().splitlines())}
            for file in (program, manifest):
                shutil.copy2(root / file, cwd / file)
            command = [runtime, cli, "run-aot", "--manifest", cwd / manifest,
                       "--sha256", pins[manifest], "--runtime", runtime]
        else:
            site = cwd / "renamed"
            shutil.copy2(root / ("jit" if mode == "jit" else name), site)
            command = [site]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        def get(path):
            client = HTTPConnection("127.0.0.1", port, timeout=8)
            try:
                client.request("GET", path)
                response = client.getresponse()
                return response.status, response.read().decode(), response.getheader("cache-control")
            finally:
                client.close()

        env = dict(PATH="/usr/bin:/bin", HOME=tmp, TMPDIR=tmp, PORT=str(port),
                   NODE_ENV="production", TELEMETRY_OFF="1")
        settings = cwd / "settings.json"
        plugin = cwd / "adapter #1.mjs"
        if case not in ("bare", "cold"):
            absolute = case != "relative"
            env["TEST_SETTINGS"] = str(settings) if absolute else settings.name
            env["TEST_PLUGIN"] = str(plugin) if absolute else plugin.name
            if case == "malformed":
                settings.write_text('{"label":"PRIVATE_INCOMPLETE')
            elif case != "missing":
                settings.write_text('{"label":42}' if case == "invalid" else '{"label":"external"}')
            if case != "broken":
                (cwd / "helper.mjs").write_text("export const tag='late:'")
                plugin.write_text("import {tag} from './helper.mjs';export default x=>tag+x")
        if case == "override":
            env["TEST_OVERRIDE"] = "override"
        log = root / f"{mode}-{case}.log"
        with log.open("w") as output:
            child = subprocess.Popen(command, cwd=cwd, env=env, stdout=output, stderr=output)
            try:
                deadline = time.monotonic()+15
                while True:
                    try:
                        if case == "cold":
                            with socket.create_connection(("127.0.0.1", port), timeout=2):
                                pass
                            break
                        asset = get("/style.css")
                        break
                    except ConnectionRefusedError:
                        if child.poll() is not None or time.monotonic() > deadline:
                            raise RuntimeError(f"did not listen, see {log}")
                        time.sleep(.04)
                if case != "cold":
                    with ThreadPoolExecutor(3) as pool:
                        first = list(pool.map(get, ["/__absolute/ready", "/label", "/lazy"]))
                    ready, label, lazy = first
                    calls = [get("/plugin") for _ in range(2)]
                    again = get("/label")
                    unknown = get("/unknown")
                    after = get("/style.css")
            finally:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
        text = log.read_text()
        if case == "cold":
            return dict(mode=mode, case=case, statuses=[], checks=dict(
                lazy="INIT_BEGIN" not in text, shutdown=child.returncode == 143,
                drained="[absolutejs] drained" in text))
        failed = case in ("missing", "invalid", "malformed")
        expected = {"bare":"default", "override":"override"}.get(case, "external")
        responses = [*first, *calls, again, unknown]
        checks = dict(asset=asset[:2] == (200,"body{color:teal}\n") == after[:2],
                      once=text.splitlines().count("INIT_BEGIN") == 1, shutdown=child.returncode == 143,
                      private=all(not any(token in body for token in
                          ("PRIVATE_", tmp, "adapter #1", "settings.json", "build-only", "server.js"))
                          for _, body, _ in responses))
        if failed:
            checks.update(unavailable=all(status == 503 and cache == "no-store" and body == "Service unavailable"
                                          for status, body, cache in responses),
                          diagnostic=text.count("Failed to load embedded runtime") == 1)
        else:
            checks.update(ready=ready[0] == 200, label=label[:2] == (200, expected) == again[:2],
                          bundled=lazy[:2] == (200, "bundled"), unknown=unknown[0] == 404)
            if case == "broken":
                checks["missing_plugin"] = (all(r[0] == 500 for r in calls)
                                            and "Cannot find module" in text)
            elif case != "bare" and mode in ("aot", "shared"):
                checks["closed"] = (all(r[0] == 500 for r in calls)
                                    and "--aot-allow-code-from-disk" in text)
            else:
                value = "disabled" if case == "bare" else "late:external"
                checks["plugin"] = all(r[:2] == (200, value) for r in calls)
        return dict(mode=mode, case=case, checks=checks, statuses=[r[0] for r in responses])


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    if (root / "src").exists():
        sys.exit("fixture source directory is still present")
    failed = False
    for mode in ("jit", "aot", "shared", "aot-disk", "shared-disk"):
        for case in ("cold", "bare", "override", "relative", "broken", "missing", "invalid", "malformed"):
            row = probe(root, mode, case)
            print(json.dumps(row), flush=True)
            failed |= not all(row["checks"].values())
    sys.exit(int(failed))
