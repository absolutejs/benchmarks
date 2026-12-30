"""Paired API isolation on local Linux. Reuse the CRM load client unchanged."""
import http.client
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

from crm_load import WORK, api, driver, server
from run import digest

LAYERS = ("crm", "raw", "elysia", "wrapper", "absolute")
MODES = ("jit", "aot")
ROUNDS = 8
SECONDS = {"crm": 6, "raw": 3, "elysia": 3, "wrapper": 3, "absolute": 3}


def order():
    for i in range(ROUNDS):
        offset = i % len(LAYERS)
        for layer in LAYERS[offset:]+LAYERS[:offset]:
            for mode in MODES[::(-1 if i % 2 else 1)]:
                yield i, layer, mode


def name(layer, mode):
    return ("absolute" if layer == "wrapper" else layer)+"-"+mode


def artifacts(root):
    result = {}
    for layer in LAYERS:
        for mode in MODES:
            binary = name(layer, mode)
            if binary in result:
                continue
            folder = root/binary
            value = digest(folder/"site")
            if mode == "aot" and layer in ("crm", "wrapper"):
                manifest = json.loads((folder/"site.aot.json").read_text())
                if value != manifest["standalone"]["sha256"]:
                    raise ValueError("manifest mismatch")
            result[binary] = value
    return result


def probe(port, layer):
    api(port)
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        if layer in ("wrapper", "absolute"):
            client.request("GET", "/probe-mode")
            res = client.getresponse()
            if res.status != 200 or res.read().strip(b'"') != (b"off" if layer == "wrapper" else b"on"):
                raise ValueError("wrong plugin mode")
        client.request("GET", WORK["api"][1][0], headers={"HX-Request": "true"})
        res = client.getresponse()
        if res.status != 200 or res.read() != b"<p>No leads yet.</p>":
            raise ValueError("wrong HTMX response")
    finally:
        client.close()


def pressure():
    first = Path("/proc/pressure/cpu").read_text().splitlines()[0]
    return int(first.split("total=")[1])


def sample(root, layer, mode, smoke=False):
    binary = name(layer, mode)
    with patch.dict(os.environ, CRM_PROBE_PLUGIN="off" if layer == "wrapper" else "on"):
        with server(root, binary) as (pid, port):
            probe(port, layer)
            start = time.monotonic()
            before = pressure()
            row = driver(root, pid, port, WORK["api"][1], 1 if smoke else SECONDS[layer])
            row["host_cpu_pressure"] = (pressure()-before)/1e6/(time.monotonic()-start)
            return row


def main(root, smoke):
    hashes = artifacts(root)
    if smoke:
        for layer in LAYERS:
            for mode in MODES:
                row = sample(root, layer, mode, True)
                print(layer, mode, round(row["rps"]), row["client_cpu_ms"], flush=True)
        return
    rows = []
    for i, layer, mode in order():
        print(i, layer, mode, time.strftime("%T"), file=sys.stderr, flush=True)
        phase = sample(root, layer, mode)
        rows.append(dict(round=i, layer=layer, mode=mode, phase=phase))
        (root/"progress.json").write_text(json.dumps(rows))
    if hashes != artifacts(root):
        raise ValueError("changed artifacts")
    print(json.dumps(dict(artifacts=hashes, rows=rows), indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2:] == ["--smoke"])
