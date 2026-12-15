# Compute over HTTP

Download [the interactive report](HTTP.html) and open it offline to compare throughput, latency, CPU and memory. [Raw measurements](results/http/) include excluded cases.

## Results on 15 December 2026

For this edge detector, keep the Elysia route in TypeScript and use a Rust child process for CPU-heavy work when native crashes need isolation. At eight concurrent uploads it delivered about twice the throughput and cut p95 latency from 48–49 ms to 26–28 ms. At one connection upload throughput improved, but p95 moved in opposite directions on the two runners.

Each cell is Rust process throughput divided by TypeScript thread throughput. Both [hosted jobs](https://github.com/absolutejs/benchmarks/actions/runs/49478699947) ran [the same harness](https://github.com/absolutejs/benchmarks/tree/3584c5c/compute) on AMD EPYC 9V45 with Bun 1.4.4, Elysia 2.0.0-rc.1, Absolute 0.20.0-beta.505, Compute 0.4.0 and rustc 1.100.1.

| Input | Connections | Run 1 | Run 2 |
| --- | ---: | ---: | ---: |
| Local | 1 | 3.95× | 3.87× |
| Local | 8 | 4.01× | 4.01× |
| Copy | 1 | Excluded | 1.82× |
| Copy | 8 | 1.98× | 2.16× |
| Upload | 1 | 1.55× | 1.62× |
| Upload | 8 | 1.95× | 2.00× |

Run 1's single-connection copy case exceeded the 20% throughput spread limit for Rust threads. The other 11 cases passed. Two jobs show repeatability on this machine class and workload only.

### What process isolation costs

Comparing Rust against Rust, the child process handled 97–101% of thread throughput with worker-local input. For uploads it handled 68–70% at one connection and 88–91% at eight. A native thread shares the server's crash risk. Keep reusable inputs in the worker when possible and measure the actual payload path before choosing an isolation mode.

| Eight uploads | Run 1 req/s | Run 2 req/s | Run 1 p95 ms | Run 2 p95 ms | Run 1 peak MiB | Run 2 peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TypeScript thread | 202 | 208.5 | 49.23 | 48.03 | 314.1 | 293.4 |
| TypeScript process | 188.5 | 203.5 | 50.87 | 47.30 | 303.0 | 299.5 |
| Rust thread | 408.5 | 489 | 27.56 | 22.96 | 280.9 | 288.4 |
| Rust process | 392 | 421.5 | 27.54 | 26.12 | 292.1 | 303.9 |

With eight connections, switching from local input to uploads raised Rust process peak RSS from about 108 MiB to 292–304 MiB. Budget for in-flight bodies and copies when sizing concurrency. The earlier worker-only benchmarks use different conditions, so their ratios cannot be used to calculate HTTP overhead here.

## What each request does

An AbsoluteJS production server with an empty manifest and an Elysia route parses a query ID, awaits one Compute task and returns JSON. A separate keep-alive HTTP client checks every ID and edge count (47,631). Each task scans the same 1920 × 1080 grayscale dashboard screenshot using TypeScript or optimized Rust via Bun FFI. The worker always recomputes the answer.

- **Local** uses GET and keeps the decoded frame in the worker.
- **Copy** uses GET and passes 2,073,600 bytes from the server to the worker on every request.
- **Upload** uses POST and sends the same raw frame over HTTP before passing it to the worker.

One or eight connections each maintain one outstanding request. All modes have one worker, eight pending slots and a 2.5 s task timeout. Server and worker share one pinned CPU. The client runs on a separate core. Eight connections test queueing on a single worker. The loopback test leaves out TLS, external network latency, image decoding, databases, cold starts and unrelated routes.

## Reading the results

Each runner measures four blocks with balanced mode order. Each sample starts a fresh server, warms up and measures at least 2.5 seconds. Bars show medians of four samples, including medians of client latency percentiles. Throughput comparisons use the median of the four within-block ratios calculated from request counts and elapsed times. Sampled peak RSS sums server and child memory every 50 ms. This can count shared pages twice and miss brief spikes.

We exclude an entire case on that runner if any mode has a fastest rate over 1.2× its slowest, client CPU at least 85%, competing CPU work over 20% or memory pressure over 1%. The report checks sample order and completeness and rejects smoke runs.

## Reproduce

Run the [Compute HTTP workflow](../.github/workflows/compute-http.yml) for two independent Ubuntu jobs. For a short Linux check with Bun, rustc, Python 3.11+ and systemd user scopes, run from the repository root.

```sh
cd compute
export KERNEL_DIR=$(mktemp -d /tmp/abs-kernels-XXXXXX)
systemd-run --user --scope -p MemoryMax=768M -p MemorySwapMax=0 -p CPUQuota=200% -p TasksMax=96 nice -n 15 timeout 660 bash -c '
  bun install --ignore-scripts --frozen-lockfile &&
  rustc -O --crate-type cdylib kernel.rs -o "$KERNEL_DIR/rust.so" &&
  python3 -B http_bench.py --smoke > "$KERNEL_DIR/smoke.json"'
```

Omit `--smoke` and change the output filename for a full run. To inspect the archived runs from this directory, use the following commands.

```sh
for file in results/http/*.json; do python3 -B http_bench.py --report "$file"; done
python3 -B http_bench.py --html results/http/*.json > /tmp/compute-report.html
```
