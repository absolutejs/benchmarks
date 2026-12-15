# Compute worker comparison

Use the manual Compute benchmark workflow or run locally on Linux with Bun,
Rust (including wasm32-unknown-unknown), Go, GCC and systemd user scopes.

```sh
cd compute
export KERNEL_DIR=$(mktemp -d /tmp/abs-kernels-XXXXXX)
systemd-run --user --scope -p MemoryMax=768M -p MemorySwapMax=0 -p CPUQuota=100% -p TasksMax=96 nice -n 15 timeout 240 bash -c '
  bun install --ignore-scripts --frozen-lockfile &&
  bun run typecheck && bun run build && bun test scripts/integration.test.ts &&
  bash run.sh --smoke && bash run.sh --smoke --dashboard'
```

Run full comparisons on a quiet runner without `--smoke`. GitHub permits two
CPUs under the same memory cap. Each sample requires 3 GiB free on the host.
Only load libraries you built yourself in a private directory. All five
implementations count high-contrast pixels using a four-neighbor Laplacian
on 1920×1080 grayscale frames. The default uses four seeded noise frames.
Use `--dashboard` for one decoded frame of UI content from the
[desktop and phone screenshots](https://github.com/absolutejs/metrics/tree/a0187b6/docs)
of Compute with synthetic jobs. This fixture takes the first 1080 rows of
both images side by side and pads the right edge with black. The harness
checks the decompressed bytes against SHA-256 before sampling. All counts are checked.
Each call copies a frame through Compute's structured clone. Rust and Go
read that copy via Bun FFI. A C Node-API addon calls the very same Rust
shared library on the typed array view. Both bindings read synchronously. Wasm copies it again into linear memory.
One worker handles one call at a time and keeps modules loaded throughout.

Each of ten blocks rotates or reverses order. Each sample warms up for
eight frames and measures at least 1.2 seconds. Run `python3 report.py FILE`
to check completeness, reject smoke runs or median absolute deviation above
10% of median throughput, and calculate within-block ratios against TypeScript. Each sample also
records the nearest-rank p95 for a single awaited call including the result
check. The report shows the median of those p95s.
This compares warm end-to-end execution for one synthetic kernel. It excludes
compilation, startup, image decoding, HTTP and deployment costs. Peak RSS is
for the combined process. None of these libraries are required in AbsoluteJS.

## Choosing an execution path

| Work | Start with | Reason |
|---|---|---|
| Query a database or fetch JSON | Ordinary async Elysia handler | A worker adds a message round trip to I/O. |
| A library already has an async API that runs off-thread | Its async API | Avoid copying through a second pool. Verify event-loop responsiveness under load. |
| A CPU-heavy function whose answer belongs in this HTTP response | [Compute task](https://github.com/absolutejs/compute#share-a-typed-task-between-http-and-queue) with the request signal | Reuse a bounded pool and preserve Eden inference. |
| A report that must survive restarts | Queue with a persistent store and a bound Compute handler | Queue owns the lease and retries. Save the result idempotently under the job ID. |
| A measured numerical bottleneck | Compare optimized TS, Wasm and a trusted native library inside that task | Include copies, conversion and packaging costs for the actual payload. |

The [integration test](scripts/integration.test.ts) binds the native task
once and calls it through Eden and a Queue handler. It checks the inferred
response type, validates both completion counters and verifies rejection of
malformed native inputs. Only the server selects the binding. A fixture ID
identifies a fixed fixture so the queue payload stays small.

The FFI and Node-API examples use local Linux shared objects. Portability, release signing,
and runtime loading need separate validation for each deployment target.
Keep the library and function choices fixed by application code. Native code
shares the process and a worker cannot guarantee interruption of a native call.
Never accept a module path or library from an HTTP request.

## Results on December 14, 2026

Two GitHub runners reported the same Xeon Platinum 8573C model. Both used
[the same harness](https://github.com/absolutejs/benchmarks/commit/f393a20),
Compute 0.1.2, Bun 1.4.4, Rust 1.100.1 and Go 1.26.11. Each cell shows
median frames/second and the median of the eight ratios to TypeScript.

| Implementation | [Run 1](results/49286801064.json) | [Run 2](results/49287052791.json) |
|---|---:|---:|
| Bun TypeScript | 176.9 (1.00×) | 173.2 (1.00×) |
| Rust via FFI | 525.2 (2.98×) | 509.9 (2.95×) |
| Go via FFI | 274.4 (1.54×) | 264.8 (1.54×) |
| Rust via Wasm | 236.4 (1.36×) | 235.1 (1.36×) |

Native Rust led on this kernel in every block. The result supports testing
a native implementation inside a Compute task when a similar loop dominates
real workloads. These runs did not measure HTTP servers or language performance
outside this kernel. [First workflow](https://github.com/absolutejs/benchmarks/actions/runs/49286801064)
and [replication](https://github.com/absolutejs/benchmarks/actions/runs/49287052791).
