"""Send real signals only to disposable fixture child processes."""
import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time


def run(folder, mode, sig, scenario):
    with tempfile.TemporaryDirectory() as home:
        cwd = Path(home)
        shared = mode == "shared"
        file = cwd/"site"
        shutil.copy2(folder/("aot.aot" if shared else mode), file)
        cmd = [shutil.which("bun"), "--aot-program-file", file] if shared else [file]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=6)
            try:
                c.request("GET", path, headers={"Connection":"close"})
                r = c.getresponse()
                return r.status, r.read().decode(errors="replace")
            except OSError:
                return 0, ""
            finally:
                c.close()

        env = dict(HOME=home, TMPDIR=home, NODE_ENV="production", PORT=str(port),
                   TELEMETRY_OFF="1", PATH="/usr/bin:/bin")
        if scenario != "drain":
            env["LONG_REQUEST"] = "1"
        log = folder/f"{mode}-{sig.name}-{scenario}.log"
        with log.open("w") as output, concurrent.futures.ThreadPoolExecutor(1) as pool:
            p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=output, stderr=output)
            try:
                deadline = time.monotonic()+15
                while get("/ok") != (200, "ok"):
                    if p.poll() is not None or time.monotonic()>deadline:
                        raise RuntimeError(f"startup failed, inspect {log}")
                    time.sleep(.04)
                ready = get("/__absolute/ready")
                status, body = get("/error")
                healthy = get("/ok") == (200, "ok")
                asset = get("/style.css") == (200, "body{color:teal}\n")
                private = [get(path)[0] for path in ("/server.js.map","/fault.ts","/server.js","/sourcemaps/server.js.map")]
                slow = pool.submit(get, "/slow")
                deadline = time.monotonic()+4
                while "REQUEST_STARTED" not in log.read_text():
                    if time.monotonic() > deadline:
                        raise RuntimeError("missing barrier")
                    time.sleep(.01)
                p.send_signal(sig)
                time.sleep(.075)
                drain = get("/__absolute/ready")
                if scenario == "repeat":
                    p.send_signal(sig)
                complete = slow.result() == (200, "finished")
                exit_code = p.wait(timeout=5)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        text = log.read_text()
        return dict(mode=mode, signal=sig.name, scenario=scenario, ready=ready == (200, '{"status":"ok"}'), error=status,
                    private_error=not any(x in body for x in ("PRIVATE_TEST_EXCEPTION","fault.ts","failInsideRequest","sourceMappingURL",home)),
                    logged="TRACE" in text and "PRIVATE_TEST_EXCEPTION" in text,
                    mapped=bool(re.search(r"fault\.ts:3:13\b", text.partition("[SSR]")[2])), asset=asset, healthy=healthy, private=private,
                    unready=drain == (503, '{"status":"shutting-down"}'),
                    timeout="drain did not finish" in text,
                    repeated="again — exiting now" in text,
                    complete=complete, cleanup=text.count("CLEANUP_DONE"), exit=exit_code)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    failed = []
    for mode in ("jit", "aot", "shared"):
        for sig, scenario in ((signal.SIGTERM, "drain"), (signal.SIGINT, "drain"),
                              (signal.SIGTERM, "timeout"), (signal.SIGTERM, "repeat")):
            result = run(folder, mode, sig, scenario)
            print(json.dumps(result), flush=True)
            expected = dict(ready=True, error=500, private_error=True, logged=True,
                            mapped=True, healthy=True, asset=True, private=[404]*4,
                            timeout=scenario == "timeout", repeated=scenario == "repeat",
                            complete=scenario == "drain", cleanup=int(scenario != "repeat"),
                            exit=128 + sig, unready=sig == signal.SIGTERM)
            for key, value in expected.items():
                if result[key] != value:
                    failed.append((mode, sig.name, scenario, key))
    if failed:
        raise SystemExit(f"Failed checks {failed}")
