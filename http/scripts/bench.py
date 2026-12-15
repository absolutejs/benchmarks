"""Linux-only loopback HTTP benchmark. Run through run.sh."""

import argparse
import json
import os
import platform
import statistics
import subprocess as sp
import sys
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ["bun", "elysia", "absolute"]
PROFILE = ["omit-request-context", "omit-cache-tags", "omit-form-action-runtime"]
TICKS = os.sysconf("SC_CLK_TCK")
GROUP = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().split("0::")[
    -1
].strip().lstrip("/")


def host():
    mem = (
        int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
        // 1024
    )
    pressure = {}
    for resource in ["cpu", "memory"]:
        line = Path("/proc/pressure", resource).read_text().splitlines()[0]
        pressure[resource] = int(line.split("total=")[1])
    return dict(availableMiB=mem, load=os.getloadavg()[0], **pressure)


def cpu_sample():
    result = {}
    for line in Path("/proc/stat").read_text().splitlines():
        name, *fields = line.split()
        if name.startswith("cpu") and name[3:].isdigit():
            ticks = list(map(int, fields[:8]))
            result[int(name[3:])] = sum(ticks) - ticks[3] - ticks[4]
    return result


def cores(clients):
    before = cpu_sample()
    time.sleep(0.5)
    after = cpu_sample()
    best = {}
    groups = {}
    for cpu in sorted(os.sched_getaffinity(0), key=lambda c: after[c] - before[c]):
        group = Path(
            f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list"
        ).read_text()
        best.setdefault(group, cpu)
        groups[cpu] = group
    if len(best) < 2:
        raise RuntimeError("Need two physical cores")
    selected = list(best.values())[: clients + 1]
    if len(selected) < clients + 1:
        selected.extend(
            cpu
            for cpu in groups
            if groups[cpu] != groups[selected[0]] and cpu not in selected
        )
    if len(selected) < clients + 1:
        raise RuntimeError("Insufficient client CPUs")
    return selected[: clients + 1]


def tree(pid):
    root = Path("/proc", str(pid))
    try:
        stat = (root / "stat").read_text().rsplit(")", 1)[1].split()
        rss = int(stat[21]) * os.sysconf("SC_PAGE_SIZE")
        ticks = int(stat[11]) + int(stat[12])
        for children in root.glob("task/*/children"):
            for child in children.read_text().split():
                size, cpu = tree(child)
                rss += size
                ticks += cpu
        return rss, ticks
    except (FileNotFoundError, ProcessLookupError):
        return 0, 0


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


def launch(cpu, script, cwd, *args):
    return sp.Popen(
        [
            "taskset",
            "-c",
            str(cpu),
            "bun",
            "--no-env-file",
            ROOT / "scripts" / script,
            *map(str, args),
        ],
        cwd=cwd,
        text=True,
        stdout=sp.PIPE,
        env={**os.environ, "NODE_ENV": "production", "TELEMETRY_OFF": "1"},
    )


def combine(records):
    hist = Counter()
    for record in records:
        hist.update({int(k): v for k, v in record["bins"].items()})
    count = sum(r["count"] for r in records)
    if not count or count != sum(hist.values()):
        raise RuntimeError("Bad histogram")
    result = {
        "count": count,
        "ms": max(r["ms"] for r in records),
        "clientCpuMs": [r["clientCpuMs"] for r in records],
    }
    result["rps"] = round(1000 * count / result["ms"])
    total = 0
    for us in sorted(hist):
        total += hist[us]
        for p in (50, 95, 99):
            if total * 100 >= p * count:
                result.setdefault(f"p{p}us", us)
    return result


def run(
    mode,
    cpus,
    cwd,
    duration,
    *,
    server_script="server.ts",
    server_args=None,
    connections=8,
    client_args=(),
):
    if host()["availableMiB"] < 3072:
        raise RuntimeError("Less than 3 GiB available before launch")
    server = launch(cpus[0], server_script, cwd, *(server_args or (mode,)))
    try:
        line = server.stdout.readline().strip()
        if not line.startswith("PORT="):
            raise RuntimeError(f"{mode} startup: {line}")
        clients = []
        start_at = round(time.time() * 1000) + 1000
        try:
            for cpu in cpus[1:]:
                clients.append(
                    launch(
                        cpu,
                        "client.ts",
                        cwd,
                        int(line[5:]),
                        connections // (len(cpus) - 1),
                        duration,
                        start_at,
                        *client_args,
                    )
                )
            if any(c.stdout.readline().strip() != "MEASURE" for c in clients):
                raise RuntimeError("Client failed during warm-up")
            start = host()
            busy = cpu_sample()
            peak, ticks = tree(server.pid)
            client_peak = 0
            while any(c.poll() is None for c in clients):
                peak = max(peak, tree(server.pid)[0])
                client_peak = max(client_peak, sum(tree(c.pid)[0] for c in clients))
                if host()["availableMiB"] < 2048:
                    raise RuntimeError("Less than 2 GiB available during measurement")
                time.sleep(0.05)
            end = host()
            _, final = tree(server.pid)
            done = cpu_sample()
            if any(c.returncode for c in clients) or server.poll() is not None:
                raise RuntimeError("Unexpected process exit")
            row = combine(
                [
                    json.loads((cwd / f"client-{c.pid}.json").read_text())
                    for c in clients
                ]
            )
            ms = row["ms"]
            server_ms = (final - ticks) * 1000 / TICKS
            return dict(
                mode=mode,
                **row,
                serverCpuMs=server_ms,
                serverUsPerRequest=round(server_ms * 1000 / row["count"], 3),
                clientCpuPct=round(100 * max(row["clientCpuMs"]) / ms, 1),
                serverCpuPct=round(100 * server_ms / ms, 1),
                serverPeakMiB=round(peak / 2**20, 1),
                clientPeakMiB=round(client_peak / 2**20, 1),
                load=start["load"],
                availableMiB=start["availableMiB"],
                otherBusyPct=[
                    round(
                        max(0, (done[c] - busy[c]) * 1000 / TICKS - used) * 100 / ms, 1
                    )
                    for c, used in zip(cpus, [server_ms, *row["clientCpuMs"]])
                ],
                cpuPressurePct=round((end["cpu"] - start["cpu"]) / (ms * 10), 2),
                memoryPressurePct=round(
                    (end["memory"] - start["memory"]) / (ms * 10), 2
                ),
            )
        finally:
            for client in clients:
                stop(client)
    finally:
        stop(server)


def summarize(rows):
    summary = {}
    reasons = []
    for mode in dict.fromkeys(row["mode"] for row in rows):
        samples = [r for r in rows if r["mode"] == mode]
        speeds = [r["rps"] for r in samples]
        if len(samples) < 4:
            reasons.append(mode + ": fewer than four samples")
        if max(speeds) > min(speeds) * 1.2:
            reasons.append(mode + ": throughput spread >20%")
        if max(r["clientCpuPct"] for r in samples) >= 85:
            reasons.append(mode + ": client saturation")
        if max(max(r["otherBusyPct"]) for r in samples) > 20:
            reasons.append(mode + ": competing work on pinned CPU")
        if max(r["memoryPressurePct"] for r in samples) > 1:
            reasons.append(mode + ": memory pressure")
        summary[mode] = {
            field: statistics.median(r[field] for r in samples)
            for field in [
                "rps",
                "p50us",
                "p95us",
                "p99us",
                "serverUsPerRequest",
                "serverPeakMiB",
                "clientCpuPct",
            ]
        }
    return {"accepted": not reasons, "reasons": reasons, "medians": summary}


def pairs(rows):
    # Positive values estimate time added by the full stack vs the variant.
    blocks = {row["block"] for row in rows}
    aligned = {(r["block"], r["mode"]): r for r in rows}
    comparisons = {}
    for mode in sorted({r["mode"] for r in rows} - {"absolute"}):
        deltas = [
            aligned[i, "absolute"]["serverUsPerRequest"]
            - aligned[i, mode]["serverUsPerRequest"]
            for i in sorted(blocks)
        ]
        comparisons[mode] = {
            "medianUs": round(statistics.median(deltas), 3),
            "rangeUs": [round(min(deltas), 3), round(max(deltas), 3)],
        }
    return comparisons


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--candidate", metavar="SHA")
    group.add_argument("--profile", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--clients", type=int, choices=[1, 2], default=1)
    args = parser.parse_args()
    if (
        not (GROUP / "memory.max").exists()
        or (GROUP / "memory.max").read_text().strip() == "max"
        or int((GROUP / "memory.max").read_text()) > 768 * 2**20
    ):
        raise RuntimeError("Run through scripts/run.sh with its memory cap")
    modes = MODES + (PROFILE if args.profile else [])
    if args.candidate:
        modes = ["absolute", "candidate"]
    cpus = cores(args.clients)
    rows = []
    duration = 350 if args.smoke else 2500
    versions = {
        name: json.loads((ROOT / "node_modules" / name / "package.json").read_text())[
            "version"
        ]
        for name in ["elysia", "@absolutejs/absolute", "@absolutejs/compute"]
    }
    if args.candidate:
        pkg = ROOT / "node_modules/@absolutejs/candidate/package.json"
        versions["candidate"] = json.loads(pkg.read_text())["version"]
        versions["candidateSha"] = args.candidate
    versions["bun"] = sp.check_output(["bun", "--version"], text=True).strip()
    with tempfile.TemporaryDirectory(prefix="abs-http-", dir="/tmp") as temp:
        cwd = Path(temp)
        (cwd / "build").mkdir()
        (cwd / "build/manifest.json").write_text("{}")
        (cwd / "absolute.config.ts").write_text("export default {}")
        blocks = 8 if args.candidate else 4
        for i in range(1 if args.smoke else blocks):
            for mode in modes if i % 2 == 0 else reversed(modes):
                row = run(mode, cpus, cwd, duration)
                rows.append(dict(block=i + 1, **row))
                print(
                    mode,
                    row["rps"],
                    row["clientCpuPct"],
                    row["otherBusyPct"],
                    file=sys.stderr,
                    flush=True,
                )
    result = summarize(rows)
    if result["accepted"]:
        result["absoluteMinusVariantCpu"] = pairs(rows)
    print(
        json.dumps(
            dict(
                utc=datetime.now(UTC).isoformat(),
                kernel=platform.release(),
                cpu=next(
                    (
                        line.split(":", 1)[1].strip()
                        for line in Path("/proc/cpuinfo").read_text().splitlines()
                        if line.startswith("model name")
                    ),
                    platform.machine(),
                ),
                cpus=cpus,
                versions=versions,
                concurrency=8,
                warmupTargetMs=1000,
                clients=args.clients,
                durationMs=duration,
                **result,
                rows=rows,
            ),
            indent=2,
        )
    )
    if not result["accepted"] and not args.smoke:
        print(result["reasons"], file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
