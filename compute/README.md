# Compute worker comparison

Use the manual Compute benchmark workflow or run locally on Linux with Bun,
Rust (including wasm32-unknown-unknown), Go, GCC and systemd user scopes.

```sh
cd compute
export KERNEL_DIR=$(mktemp -d /tmp/abs-kernels-XXXXXX)
systemd-run --user --scope -p MemoryMax=768M -p MemorySwapMax=0 -p CPUQuota=100% -p TasksMax=96 nice -n 15 timeout 240 bash -c '
  bun install --ignore-scripts --frozen-lockfile &&
  bun run typecheck && bun run build && bash run.sh --smoke'
```

Run full comparisons on a quiet runner without `--smoke`. GitHub permits two
CPUs under the same memory cap. Each sample requires 3 GiB free on the host.
Only load libraries you built yourself in a private directory. All four
implementations count high-contrast pixels using a four-neighbor Laplacian
on the same seeded 1920×1080 grayscale noise frames. All counts are checked.
Each call copies a frame through Compute's structured clone. Rust and Go
read that copy via Bun FFI. Wasm copies it again into linear memory.
One worker handles one call at a time and keeps modules loaded throughout.

Each of eight blocks rotates or reverses order. Each sample warms up for
eight frames and measures at least 1.2 seconds. Run `python3 report.py FILE`
to check completeness, reject smoke runs or median absolute deviation above
10% of median throughput, and calculate within-block ratios against TypeScript.
This compares warm end-to-end execution for one synthetic kernel. It excludes
compilation, startup, image decoding, HTTP and deployment costs. Peak RSS is
for the combined process. None of these libraries are required in AbsoluteJS.
