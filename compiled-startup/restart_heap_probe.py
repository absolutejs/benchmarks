"""Inject counters into a disposable compiler's JIT template only."""
from pathlib import Path
import sys
from instrument import replace

PROBE = """
import {heapStats as crmStats} from "bun:jsc";
let crmDone = 0;
function crmSample(stage) {
    const {heapUsed, heapTotal, external, arrayBuffers, rss} = process.memoryUsage();
    const {mimalloc, heapSize, heapCapacity, extraMemorySize, objectCount} = crmStats();
    console.error("CRM_HEAP " + JSON.stringify({stage, heapUsed, heapTotal, external,
        arrayBuffers, rss, heapSize, heapCapacity, extraMemorySize, objectCount,
        allocated:mimalloc.allocated.current, committed:mimalloc.committed.current,
        huge:mimalloc.malloc_huge.current, allocatedPeak:mimalloc.allocated.peak,
        allocatedTotal:mimalloc.allocated.total, ns:Bun.nanoseconds()}));
}
crmSample("ready");
"""


def instrument(modules, *, minimal=False, async_gc=False):
    compiler, = (modules/"@absolutejs/absolute/dist/cli").glob("compile-*.js")
    # Bun may hard-link this file to its global cache.
    source = compiler.read_bytes()
    compiler.unlink()
    compiler.write_bytes(source)
    if async_gc:
        token = "const mod = await SERVER_MODULE(runtimeDir);"
        replace(compiler, token, token+' if (process.env.CRM_HEAP_GC === "sync") Bun.gc(true);'
                ' else if (process.env.CRM_HEAP_GC === "async") Bun.gc(false);')
        return
    if minimal:
        token = "const mod = await SERVER_MODULE(runtimeDir);"
        replace(compiler, token, token+' if (process.env.CRM_HEAP_GC === "sync") Bun.gc(true);')
        return
    token = "const server = Bun.serve({"
    replace(compiler, token, PROBE + token)
    token = "const { configPath, runtimeDir } = await materializeRuntimeFiles();"
    replace(compiler, token, 'crmSample("start");'+token+'crmSample("materialized");')
    token = "const mod = await SERVER_MODULE(runtimeDir);"
    replace(compiler, token, token+"""
        crmSample("loaded");
        if (process.env.CRM_HEAP_GC === "sync") Bun.gc(true);
        crmSample("dispatch");
    """)
    replace(compiler, "if (runtimeFetch) return runtimeFetch(request);", """
        if (runtimeFetch) {
            const response = await runtimeFetch(request);
            if (++crmDone === 8) {
                crmSample("end");
                setTimeout(() => crmSample("idle"), 500);
            }
            return response;
        }""")


if __name__ == "__main__":
    instrument(Path(sys.argv[1]), minimal=sys.argv[2:] == ["--minimal"],
               async_gc=sys.argv[2:] == ["--async-gc"])
