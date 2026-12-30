"""Instrument disposable copies of the pinned baseline package only."""
from pathlib import Path
import sys


def probe(label):
    return ('journal({event:"probe", name:"' + label +
            '", heap:(await import("bun:jsc")).heapStats().heapSize});\n')


def instrument(path, variant):
    original = path.read_text()
    start = original.index('    await Promise.all([\n      tracePhase("vendor/angular-client"')
    end = original.index('    process.env.ABSOLUTE_BUILD_DIR', start)
    block = original[start:end]
    if "serial" in variant:
        _, client, server, _ = block.splitlines()
        block = "    await " + client.strip().rstrip(",") + ";\n    await " + server.strip() + ";\n"
    collect = "Bun.gc(true);\n" if "gc" in variant else ""
    edited = (original[:start] + probe("before") + collect + probe("ready") + block
              + probe("finished") + original[end:])
    if "double" in variant:
        hook = '({ diagnostics } = await traceAngularPhase("aot/perform-compilation"'
        if edited.count(hook) != 1:
            raise ValueError("unexpected Angular compilation site")
        edited = edited.replace(hook, "Bun.gc(true);\n    " + hook)
    path.write_text(edited)


if __name__ == "__main__":
    for name in ("build.js", "index.js"):
        instrument(Path("dist")/name, sys.argv[1])
