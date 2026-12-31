# Route inspection and garbage collection in Linux JIT

The [CRM follow-up](FIRST_BURST.md) measures kernel process high-water marks under concurrent first requests.

**Keep automatic collection.** Reading Elysia's routes shifted a young-generation collection earlier in this fixture. A single RSS reading at 92 requests overstated how much additional memory the live check required across the run.

## What changed

On the same older executable, reading 137 routes increased the reported heap capacity by a median 912 KiB. The control marker pair showed zero change. On the fixed build, the getter also added 912 KiB and building the policy added another 16 KiB. These are capacity deltas at the instrumentation points.

In nine of ten traced read runs the first post-inspection Eden collection started between requests 32 and 64. In the matching control, eight of ten started after request 128. On the fixed build with normal collection, eight of ten started between requests 32 and 64. This timing helps explain why the same process can have very different RSS at a single checkpoint. It does not identify the allocator responsible for every resident page.

In the read versus control pairs the median RSS difference was **+20.94 MiB at request 92**, but only **+1.21 MiB comparing each process's highest sample**. The largest measured request time among requests 2–92 rose by a paired median 32.85 ms. The earlier [idle experiment](GUARD_MEMORY.md) found that the large RSS gap subsided even when traffic stopped.

## Should the framework request a collection?

Twelve matched rounds with collector logging disabled. These are per-mode medians for the fixed executable. First response timing excludes the connection. RSS is in MiB.

| Collection | First ms | Slowest of 2–92 ms | First 92 summed ms | Highest sampled RSS | RSS after 512 | RSS after 0.5 s idle |
|---|---:|---:|---:|---:|---:|---:|
| Automatic | 155.06 | 32.21 | 246.90 | 114.46 | 100.86 | 99.10 |
| Async request | 188.20 | 2.80 | 277.04 | 113.84 | 100.26 | 98.79 |
| Sync request | 190.78 | 2.81 | 266.99 | 99.37 | 97.89 | 95.22 |

Within-round differences tell the tradeoff more directly. Sync reduced the highest sampled RSS in all twelve pairs by a median 15.05 MiB. It also delayed the first response in ten pairs by a median 37.30 ms across all pairs. The slowest later request in the burst improved by a paired 28.27 ms. Async moved the collection earlier with only 0.62 MiB less maximum sampled RSS and 18.21 ms more first-response time. Neither intervention demonstrated a consistent improvement in total request time.

All 44,032 public documents and 552 mixed guard responses passed. Keep the live check and avoid forcing collection on the first request. Before considering a memory-focused option, measure actual process high-water marks and concurrent first requests on a representative application. This run covers sequential JIT traffic only.

## How to interpret these measurements

Follow-up to the [short-burst RSS experiment](GUARD_MEMORY.md). On WSL x64, compile the same public-page fixture from two verified archives under patched Bun 1.5.0+absolute.1 and Elysia 2.0.0-rc.13. Run sequentially on CPUs 0 and 2 in a two-CPU, 4 GiB scope. The instrumented executables are unsigned local diagnostics. No framework package or release default changes.

The previous executable has two modes. Control logs markers without reading routes. Read evaluates the live routes once. The fixed executable always computes the actual guard policy, including the same getter. Normal leaves collection to JavaScriptCore. Async calls Bun.gc(false) once immediately after the policy returns and sync calls Bun.gc(true) there. All five modes log the same four memory markers. Only use the previous package for public traffic.

The [traced series](results/guard-gc.json) contains ten balanced rounds of five modes with BUN_JSC_logGC=true. The [timing series](results/guard-gc-quiet.json) contains twelve balanced rounds of the three fixed modes with that variable absent. Each round rotates the order, reversing direction after each complete rotation. Check the status and exact body of each alternating public document, then check zero guard calls and zero renders. A separate correctness run uses the same fixed executable with launch-only allow and deny hooks. Each must invoke the hook 46 times in 92 requests, render 46 or zero times respectively and leave the unrelated public page stored.

Each mark stores heapUsed, heapTotal and external in bytes from process.memoryUsage(), then Bun.nanoseconds(). Changes in heap capacity are neither cumulative allocation volume nor retained object size. Marker timing includes logging overhead. Event arrays record start and completion checkpoints, collection type, before and after heap sizes in the runtime's reported KB and cycle duration in ms. Cycle duration includes concurrent work. Each checkpoint bounds the event by the first observed stderr byte offset after the event. A collector can start during idle and still be running when the process shuts down. Unfinished events have no completion size or duration.

Read RSS in KiB from smaps_rollup. The maximum is the highest sampled value, which can miss short peaks. Time in ns covers loopback requests including response reads. First starts after connection. Burst sums requests 1–92. Worst is the slowest of requests 2–92. Warm is the median over 129–512. Total sums all 512. These sums exclude the gaps between requests used for sampling.

## Reproduce

Follow the [memory experiment setup](GUARD_MEMORY.md#reproduce) through dependency installation. Start with a fresh export, the same verified archives and candidate first on PATH.

```bash
(
    cd "$tmp/source"
    PROFILE_GC=1 bash "$bench/live-guard.sh" "$tmp/gc" "$receipts"/3b0a4d3ca936*/absolutejs-*.tgz "$receipts"/dcb9cebaa4ce*/absolutejs-*.tgz
)
taskset -c 0,2 python3 -B guard_gc.py "$tmp/gc" >"$tmp/traced.json"
taskset -c 0,2 python3 -B guard_gc.py "$tmp/gc" --quiet >"$tmp/quiet.json"
taskset -c 0,2 python3 -B check_guard_gc.py "$tmp/gc"
python3 -B guard_gc_stats.py "$tmp/traced.json" "$tmp/quiet.json"
python3 -B -m unittest
```
