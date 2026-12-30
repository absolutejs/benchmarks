"""Local Linux child processes only. Preserve raw streams outside the repository."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from uuid import UUID
from collections import Counter
import tempfile
import time


def probe(root, mode):
    with tempfile.TemporaryDirectory(prefix="trace site ") as tmp:
        cwd = Path(tmp)
        if mode == "shared":
            runtime = str(Path(shutil.which("bun")).resolve())
            cli = Path.cwd() / "dist/cli/index.js"
            for file in ("aot.aot", "aot.aot.json"):
                shutil.copy2(root / file, cwd / file)
            command = [runtime, cli, "run-aot", "--manifest", cwd / "aot.aot.json",
                       "--sha256", (root / "pin").read_text().split()[0], "--runtime", runtime]
        else:
            command = [shutil.copy2(root / mode, cwd / "site")]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        def get(path, edge):
            client = HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                headers = {"x-request-id":"ignored"}
                if path == "/custom":
                    headers["accept"] = "text/html"
                if edge:
                    headers["x-edge-id"] = edge
                client.request("GET", path, headers=headers)
                response = client.getresponse()
                body = response.read().decode()
                return (path, response.status, response.getheader("x-request-id"),
                        "PRIVATE_" not in body, "render-ok" in body, "handled" in body,
                        "fallback-error" in body)
            finally:
                client.close()

        env = dict(PATH="/usr/bin:/bin", HOME=tmp, TMPDIR=tmp, PORT=str(port),
                   NODE_ENV="production", TELEMETRY_OFF="1")
        stdout = root / f"{mode}.out"
        stderr = root / f"{mode}.err"
        with stdout.open("w") as out, stderr.open("w") as err, ThreadPoolExecutor(10) as pool:
            child = subprocess.Popen(command, cwd=cwd, env=env, stdout=out, stderr=err)
            try:
                deadline = time.monotonic()+15
                while True:
                    try:
                        with socket.create_connection(("127.0.0.1",port), timeout=1):
                            break
                    except ConnectionRefusedError:
                        if child.poll() is not None or time.monotonic() > deadline:
                            raise RuntimeError(f"did not listen, see {stderr}")
                        time.sleep(.04)
                jobs = [("/page/ok","page-a"),("/page/fail","fail-a"),("/custom","custom-a"),
                        ("/status","conflict"),("/unknown","unknown"),("/page/ok","page-b"),
                        ("/page/fail","fail-b"),("/status","bad id"),("/status",None),
                        ("/override","override")]
                pending = [pool.submit(get,*item) for item in jobs]
                rows = [job.result() for job in pending]
                for name in ("early", "late"):
                    jobs.append(("/page/"+name, name))
                    rows.append(get("/page/"+name, name))
                rows.append(get("/__absolute/ready","healthy"))
                rows.append(get("/style.css","style"))
                slow = pool.submit(get,"/slow","last")
                deadline = time.monotonic()+5
                while '"slow-start"' not in stdout.read_text():
                    if time.monotonic()>deadline:
                        raise RuntimeError("slow request did not start")
                    time.sleep(.01)
                child.terminate()
                time.sleep(.07)
                rows.append(get("/__absolute/ready","draining"))
                rows.append(slow.result())
                child.wait(timeout=5)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        events = [json.loads(line) for line in stdout.read_text().splitlines() if line.startswith("{")]
        return check(mode, jobs, rows, events, child.returncode, stderr.read_text())


def check(mode, jobs, rows, events, exit_code, errors):
    def group(name):
        return [item for item in events if item.get("event") == name]

    logs = [item for item in events if item.get("msg") == "request"]
    traffic = rows[:-4] + [rows[-1]]
    expected = Counter((r[0], r[2], r[1]) for r in traffic)
    actual = Counter((r["path"], r["requestId"], r["status"]) for r in logs)
    status = [200,500,422,409,404,200,500,409,409,503,200,200,200,200,503,200]
    ids = [r[2] for r in rows]
    generated = [ids[i] for i in (7,8)]
    access = (actual == expected and all(
        r["method"] == "GET" and r["durationMs"] >= 0 and
        r["level"] == ("error" if r["status"] >= 500 else "warn" if r["status"] >= 400 else "info")
        for r in logs))
    custom = group("custom")
    reports = group("report")
    expected_reports = Counter([("fail-a","page","/page/fail"),("fail-b","page","/page/fail"),
                                ("early","stream","/page/early"),("late","stream","/page/late")])
    report_ids = all(r.get("current") == r.get("requestId") == r.get("trace") and
                     r.get("method") == "GET" and r.get("framework") == "react" for r in reports)
    spans = Counter((trace,name) for trace in ("fail-a","fail-b","page-a","page-b","early","late")
                    for name in ("render.page","render.response"))
    def span_keys(key):
        return Counter((s.get("trace"), s["name"]) for s in group(key))

    def span_status(s):
        failed = s["trace"] in ("fail-a","fail-b") and s["name"] == "render.page"
        return s["status"] == (2 if failed else 0) and s["exceptions"] == int(failed)

    checks = dict(
        http=[r[1] for r in rows] == status and rows[0][4] and rows[5][4] and rows[2][5],
        convention=rows[1][6] and rows[6][6] and not rows[2][6],
        private=all(r[3] for r in rows),
        proxy=all(ids[i] == edge for i, (_,edge) in enumerate(jobs) if i not in (7,8)),
        minted=len(set(generated)) == 2 and all(v and UUID(v).version == 4 for v in generated),
        access=access, probes=ids[-4:] == ["healthy", None, "draining", "last"],
        custom=len(custom)==1 and custom[0].get("current")==custom[0]["edge"]==custom[0]["echo"]=="custom-a"
               and "PRIVATE_CUSTOM" not in errors,
        reports=Counter((r["trace"],r["kind"],r["path"]) for r in reports)==expected_reports and report_ids,
        spans=span_keys("start")==spans==span_keys("end"),
        context=all(s.get("current")==s.get("trace") for s in group("start")+group("end"))
                and all(s.get("original")==s.get("trace") for s in group("end")),
        span_status=all(span_status(s) for s in group("end")),
        lazy=len(group("init"))==1 and events[0]=={"event":"init"},
        drain=exit_code==143 and [e.get("event") for e in events if e.get("event") in
              ("slow-start","slow-finish","cleanup")]==["slow-start","slow-finish","cleanup"]
              and all(s.get("current")==s.get("trace")=="last" for s in group("slow-start")+group("slow-finish"))
              and group("cleanup")==[{"event":"cleanup"}])
    return dict(mode=mode, checks=checks, access_lines=len(logs), reports=len(reports),
                ended_spans=len(group("end")), exit=exit_code)


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    if (root / "src").exists():
        sys.exit("move the source away first")
    failed = False
    for mode in ("jit","aot","shared"):
        result = probe(root,mode)
        print(json.dumps(result),flush=True)
        failed |= not all(result["checks"].values())
    sys.exit(int(failed))
