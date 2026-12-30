"""Time uninstrumented package builds using the same response gates as run.py."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile
from run import ROUTES, digest, measure


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workload", choices=ROUTES)
    parser.add_argument("directory", type=Path)
    parser.add_argument("launcher", type=Path)
    parser.add_argument("--compare-launcher", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    bun = Path(shutil.which("bun")).resolve()
    manifest = root/"aot.aot.json"
    commands = dict(jit=[root/"jit"], aot=[root/"aot"],
                    shared=[bun, "--aot-program-file", root/"aot.aot"],
                    verified=[bun, args.launcher.resolve(), "run-aot", "--manifest",
                              manifest, "--sha256", digest(manifest), "--runtime", bun])
    files = {f.name: digest(f) for f in [bun, manifest, root/"jit", root/"aot", root/"aot.aot"]}
    if args.compare_launcher:
        previous = args.compare_launcher.resolve()
        current = commands["verified"]
        commands = dict(previous=[bun, previous, *current[2:]], current=current)
        files["previous_cli"] = digest(previous)
        files["current_cli"] = digest(args.launcher.resolve())
    samples = []
    order = list(commands)
    for iteration in range(5):
        for mode in order:
            with tempfile.TemporaryDirectory() as cwd:
                for cache in (["fresh", "restart"] if mode == "jit" else ["fresh"]):
                    row = measure(args.workload, mode, commands[mode], cwd)
                    if mode == "jit":
                        marker, = Path(cwd).glob("absolutejs-compiled-runtime-*/.ready")
                        row["files"] = sum(p.is_file() for p in marker.parent.rglob("*"))
                    samples.append(dict(row, cache=cache, iteration=iteration))
        order = order[1:] + order[:1]
    print(json.dumps(dict(workload=args.workload, kernel=platform.release(),
                          cpus=sorted(os.sched_getaffinity(0)), sha256=files, samples=samples), indent=2))


if __name__ == "__main__":
    main()
