"""Bounded loopback comparison of worker isolation and input placement."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "http/scripts"))
import bench

MODES = ["ts-thread", "rust-thread", "ts-process", "rust-process"]
CASES = [(source, n) for source in ("local", "copy", "upload") for n in (1, 8)]
# Balanced four-treatment order. Each mode occupies each position once.
ORDER = [[0, 1, 3, 2], [1, 2, 0, 3], [2, 3, 1, 0], [3, 0, 2, 1]]
DURATION = 2500


def validated(data):
    expected = [(i, MODES[k]) for i, order in enumerate(ORDER) for k in order]
    if data["smoke"] or data["duration"] != DURATION:
        raise ValueError("Smoke or short run")
    if [(c["source"], c["connections"]) for c in data["cases"]] != CASES:
        raise ValueError("Missing or reordered cases")
    for case in data["cases"]:
        rows = case["rows"]
        if [(r["block"], r["mode"]) for r in rows] != expected:
            raise ValueError("Missing or reordered modes")
        for row in rows:
            if not (
                row["count"] > 0
                and row["ms"] >= DURATION
                and round(row["count"] * 1000 / row["ms"]) == row["rps"]
                and 0 < row["p50us"] <= row["p95us"] <= row["p99us"]
            ):
                raise ValueError("Invalid HTTP measurement")
    return [(case, bench.summarize(case["rows"])) for case in data["cases"]]


def ratios(rows, num, den):
    rates = {(r["block"], r["mode"]): r["count"] / r["ms"] for r in rows}
    return [rates[i, num] / rates[i, den] for i in range(4)]


def report(data):
    for case, summary in validated(data):
        rows = case["rows"]
        print(case["source"], case["connections"], "connections")
        if not summary["accepted"]:
            print("REJECTED", *summary["reasons"])
            continue
        for mode, values in summary["medians"].items():
            print(
                mode,
                values["rps"],
                "rps",
                values["p95us"],
                "us p95",
                values["serverPeakMiB"],
                "MiB",
            )
        for num, den in [
            ("rust-process", "ts-thread"),
            ("rust-process", "rust-thread"),
            ("rust-process", "ts-process"),
            ("ts-process", "ts-thread"),
        ]:
            paired = ratios(rows, num, den)
            print(
                f"{num}/{den} {median(paired):.3f}x [{min(paired):.3f}, {max(paired):.3f}]"
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--html", nargs="+", type=Path)
    args = parser.parse_args()
    if args.html:
        runs = []
        for path in args.html:
            data = json.loads(path.read_text())
            runs.append(
                {
                    "cpu": data["cpu"],
                    "date": data["utc"][:10],
                    "cases": [
                        {
                            "values": summary["medians"],
                            "paired": median(
                                ratios(case["rows"], "rust-process", "ts-thread")
                            ),
                        }
                        if summary["accepted"]
                        else {"reasons": summary["reasons"]}
                        for case, summary in validated(data)
                    ],
                }
            )
        # The checked-in offline report doubles as its own layout.
        template = (ROOT / "HTTP.html").read_text()
        before, body = template.split('<script id="data" type="application/json">')
        _, after = body.split("</script>", 1)
        encoded = json.dumps(runs, separators=(",", ":")).replace("<", r"\u003c")
        print(
            before
            + '<script id="data" type="application/json">'
            + encoded
            + "</script>"
            + after,
            end="",
        )
        return
    if args.report:
        report(json.loads(args.report.read_text()))
        return
    cap = (bench.GROUP / "memory.max").read_text().strip()
    if (
        not cap.isdigit()
        or int(cap) > 768 * 2**20
        or int((bench.GROUP / "memory.swap.max").read_text()) != 0
    ):
        raise RuntimeError("Use a 768 MiB scope with swap disabled")
    if not (Path(os.environ["KERNEL_DIR"]) / "rust.so").is_file():
        raise RuntimeError("Build kernel.rs first")
    cpus = bench.cores(1)
    duration = 350 if args.smoke else DURATION
    versions = {
        name: json.loads((ROOT / "node_modules" / name / "package.json").read_text())[
            "version"
        ]
        for name in ("@absolutejs/compute", "@absolutejs/absolute", "elysia")
    }
    for tool in ("bun", "rustc"):
        versions[tool] = subprocess.check_output([tool, "--version"], text=True).strip()
    cases = [{"source": source, "connections": n, "rows": []} for source, n in CASES]
    result = {
        "smoke": args.smoke,
        "duration": duration,
        "cpus": cpus,
        "versions": versions,
        "utc": datetime.now(UTC).isoformat(),
        "cases": cases,
        "cpu": next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
    }
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="compute-http-") as name:
        cwd = Path(name)
        (cwd / "build").mkdir()
        (cwd / "build/manifest.json").write_text("{}")
        (cwd / "absolute.config.ts").write_text("export default {}")
        for block, order in enumerate(ORDER[:1] if args.smoke else ORDER):
            for case in cases:
                source, n = case["source"], case["connections"]
                client = ["edges"]
                if source == "upload":
                    client.append(ROOT / "dashboard.gray.gz")
                for k in order:
                    mode = MODES[k]
                    row = bench.run(
                        mode,
                        cpus,
                        cwd,
                        duration,
                        connections=n,
                        server_script=ROOT / "scripts/httpServer.ts",
                        server_args=(*mode.split("-"), source),
                        client_args=client,
                    )
                    case["rows"].append(dict(block=block, **row))
                    print(
                        block,
                        source,
                        n,
                        mode,
                        row["rps"],
                        row["serverPeakMiB"],
                        file=sys.stderr,
                        flush=True,
                    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
