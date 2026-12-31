# Live guard costs on Linux x64

The [longer JIT follow-up](GUARD_MEMORY.md) separates the temporary RSS increase from idle memory and isolates the Elysia route read.

**Keep the guard check. Investigate JIT memory first.** The fixed public build used more resident memory after warm requests in every JIT pair. A cached decision took about 10 ns in isolation. Replacing the lookup is unlikely to materially improve a millisecond-scale HTTP response.

## First guarded request after a public page

WSL Linux x64, patched Bun 1.5.0+absolute.1, Elysia 2.0.0-rc.13, 2026-12-30. All 288 launches passed with 26,496 document checks, 288 counter reads, 6,624 guard invocations and 96 expected AOT fallback warnings. Neither public page triggered fallback on the public build.

With `/other` first, the application has started before the first `/page` request. Each cell below is in milliseconds. Deltas are medians of differences against public within the same round. All 12 differences were positive for every guard case in every format.

| Format | Public | Allowed | Denied | Allowed delta | Denied delta |
|---|---:|---:|---:|---:|---:|
| JIT | 2.32 | 86.62 | 95.35 | +81.33 | +87.23 |
| Standalone AOT | 1.68 | 4.90 | 4.41 | +3.52 | +2.87 |
| Shared AOT | 1.74 | 5.09 | 5.24 | +3.26 | +3.52 |

With `/page` first, spawn through public / allowed / denied took 391 / 459 / 465 ms in JIT, 91 / 92 / 93 ms in standalone AOT and 97 / 109 / 107 ms in shared AOT. Startup variation obscures small AOT differences. Across both orders the median paired warm `/page` changes for each guarded AOT cell ranged from −77 to +22 µs. The denial returns a shorter body and the allowed handler does little work. Real SSR can cost more.

## Public requests across revisions

Each cell gives the median paired change from previous to fixed and the number of increases among 24 pairs across both orders. Warm timings refer to `/page`.

| Format | First response ms | Warm µs | First RSS MiB | RSS after 92 documents MiB |
|---|---:|---:|---:|---:|
| JIT | +14.22 (18) | −32 (11) | +4.07 (21) | +12.80 (24) |
| Standalone AOT | +0.64 (13) | −46 (10) | +2.20 (24) | +2.05 (23) |
| Shared AOT | +4.34 (14) | +36 (17) | +0.38 (20) | +0.28 (15) |

The JIT gap grows after the first response. Short runs cannot establish a leak or attribute RSS to the policy map. Next compare private anonymous and file-backed memory after longer warmup and idle periods. Keep the guard behavior identical while isolating Elysia route materialization. Avoid treating a single RSS reading as retained heap.

## Isolated inspection

Run the production source function with Elysia request bookkeeping, alternating the two lookups. Each cell shows public / mixed medians of 20 batches after five warmup batches. The live column includes reading Elysia's routes, constructing the policy and one lookup. The snapshot control supplies already materialized routes. It excludes the cost of obtaining and maintaining that snapshot. The cached column reuses the policy.

| GET routes | Live µs | Snapshot µs | Cached ns |
|---|---:|---:|---:|
| 3 | 6.2 / 8.5 | 0.54 / 0.66 | 7.0 / 14.1 |
| 131 | 275.6 / 260.0 | 23.2 / 20.5 | 9.2 / 9.8 |
| 1,027 | 3,358 / 3,007 | 323 / 271 | 9.0 / 8.7 |

Most of the isolated scan cost disappears with already materialized routes. This measures warmed source code under Bun, separate from first use in a compiled app. A build-time table alone cannot detect a guard added at launch.

## Experiment

Compare the [previous registry](https://github.com/absolutejs/absolutejs/commit/3b0a4d3ca9360eb0aec2fc3e4313f5247845d994) and [guard fix](https://github.com/absolutejs/absolutejs/commit/dcb9cebaa4ce10b13b623cb2500b37f8153d0112) on public pages. This contrast includes all changes between packages. Only the fixed build receives a launch-only guard. Its public, allow and deny cases use the same binary. Each binary includes two prerendered HTML routes, 128 API routes and a counter endpoint. The guard applies to `/page` and leaves `/other` public.

Twelve rounds rotate the four cases and shuffle the format and request order. Each launch uses a fresh working directory and a persistent loopback client. Time from spawn through the first response includes polling for the listener. Measure the other page next. Alternate both paths five more times before collecting 40 timings per path. Report medians across processes, using the per-process median for warm requests. RSS is a snapshot from /proc, including shared pages. Shared AOT uses the direct program loader. These measurements exclude a deployment verifier, physical cold disk, network traffic beyond loopback and realistic rendering work.

The runner checks exact status and body on each document, then reads live counters. Public pages must have zero guard calls and renders. Approval requires 46 calls and 46 renders, denial requires 46 calls and zero renders. Each guarded AOT process must log one runtime compilation for GET /page. The guard cases include the live router, handler or denial, and any lazy initialization. The full difference cannot be attributed to compilation alone.

## Reproduce

Use Linux x64, Python 3.11+, the local verified archives, and patched Bun 1.5.0+absolute.1 first on PATH. The build checks SHA-256 against the previously verified packages and runtime. Run inside a scope with MemoryMax=4G and CPUQuota=200%. The build script extracts dist into a fresh export with a self-link. Use a new directory per run.

```bash
set -euo pipefail
cd compiled-startup
bench=$PWD
repo=$HOME/abs/absolutejs
receipts=$repo/.git/local-receipts
tmp=$(mktemp -d)
mkdir "$tmp/source"
git -C "$repo" archive dcb9cebaa4ce10b13b623cb2500b37f8153d0112 | tar -x -C "$tmp/source"
(
    cd "$tmp/source"
    ~/.bvm/versions/1.4.4/bun install --frozen-lockfile --ignore-scripts
    bash "$bench/live-guard.sh" "$tmp/out" "$receipts"/3b0a4d3ca936*/absolutejs-*.tgz "$receipts"/dcb9cebaa4ce*/absolutejs-*.tgz
)
taskset -c 0,2 python3 -B live_guard.py "$tmp/out" >"$tmp/http.json"
cp live-policy.ts "$tmp/source/"
NODE_ENV=production taskset -c 0,2 bun "$tmp/source/live-policy.ts" >"$tmp/policy.json"
python3 -B live_guard_stats.py "$tmp/http.json" "$tmp/policy.json"
python3 -B -m unittest test_live_guard
```

Raw samples are in [HTTP](results/live-guard.json) and [policy](results/live-policy.json). The compiled fixtures and candidate runtime remain local. The signed packages cover the framework inputs. The timing data and fixture outputs are unsigned.
