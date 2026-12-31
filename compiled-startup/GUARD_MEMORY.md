# JIT memory after public page requests

The [collection timing follow-up](GUARD_GC.md) tests when the memory increase occurs and whether requesting collection helps.

## Longer public traffic

The previous 92-request result caught a transient increase in anonymous memory. The fixed build used a median 16.14 MiB more resident memory at that checkpoint in this rerun. The gap shrank to 0.09 MiB at 4,096 requests and 0.06 MiB after five idle seconds. Keep the live guard check. These measurements show no sustained increase of the original magnitude.

Medians in MiB. Deltas are medians of the eight within-pair differences, so they can differ from subtraction of the displayed medians.

| Checkpoint | Previous RSS | Fixed RSS | RSS delta | Anonymous delta | File RSS delta | Higher RSS pairs |
|---|---:|---:|---:|---:|---:|---:|
| Connected | 40.06 | 39.68 | −0.46 | −0.01 | −0.38 | 0/8 |
| 1 | 100.50 | 101.45 | +0.98 | +0.79 | +0.06 | 6/8 |
| 92 | 98.19 | 113.89 | +16.14 | +16.35 | −0.22 | 7/8 |
| 512 | 99.15 | 100.37 | +0.59 | +0.73 | −0.16 | 5/8 |
| 2,048 | 105.11 | 104.77 | −0.36 | +0.04 | −0.45 | 3/8 |
| 4,096 | 103.75 | 103.93 | +0.09 | +0.53 | −0.47 | 5/8 |
| Idle 1 s | 100.56 | 100.62 | 0.00 | +0.47 | −0.47 | 4/8 |
| Idle 5 s | 100.51 | 100.52 | +0.06 | +0.52 | −0.47 | 6/8 |

Anonymous and Pss_Anon agreed in every long-run sample. No swap usage was recorded. A small difference remains after idle. All eight fixed processes had more anonymous memory (+0.27 to +1.09 MiB), partly offset by fewer resident file pages. Five seconds of idle time and a fixed route table cannot rule out slower growth.

## Idle immediately after the burst

In [eight fresh pairs](results/guard-early-idle.json) with the same two binaries, stop at 92 responses. The median RSS gap was +21.64 MiB at that point, −0.01 MiB one second later and +0.10 MiB after five seconds. The fixed build fell from 114.02 MiB to 95.86 MiB in the first idle second. Recovery did not require more requests. The transient allocation still matters when budgeting for simultaneous worker starts. These snapshots do not capture peak RSS.

## Isolating the route getter

A single read of Elysia's 137 live routes reproduced the early increase without building the new policy map. The same executable used 21.80 MiB more RSS at 92 requests with the read enabled (+20.61 to +26.66 MiB in all eight pairs). Anonymous memory accounted for +21.85 MiB. File RSS moved by +0.03 MiB. The median RSS difference fell to +1.82 MiB at 512 requests.

This result shows the getter is sufficient to trigger the effect in this fixture. It does not measure the size of the returned array or identify a specific collector cycle. A useful next experiment would compare allocation and collection timing around the first route read while preserving the same live guard decisions. Avoid reusing build-time route metadata for authorization.

## Method

All 48 processes passed 75,200 document checks and 48 counter reads across the three runs. Follow-up to the [live guard comparison](LIVE_GUARD.md). Linux x64 under WSL, patched Bun 1.5.0+absolute.1, Elysia 2.0.0-rc.13, two logical CPUs (0 and 2), 4 GiB limit. Compile JIT sequentially from the same two signed package inputs. The rebuilt executables have new digests, recorded in the [measurements](results/guard-memory.json). Compare 3b0a4d3c with dcb9ceba. Both include 128 API routes and two unguarded stored documents.

Eight pairs alternate process order, switching the first path every two pairs. Run one fresh process at a time with a persistent loopback connection, alternating the two documents. Check every status and body. Check zero live renders and zero guard calls after the last snapshot. No forced garbage collection. Measure after connection, after 1, 92, 512, 2,048 and 4,096 responses and after 1 and 5 seconds without requests. This tests an unchanged route table with public traffic. Guarded rendering, other platforms and long-lived production workloads remain outside this comparison.

Use Linux smaps_rollup for RSS and anonymous pages. Pss_Anon weights anonymous pages by sharing. Read RssFile and VmRSS from status immediately afterward for comparison with the earlier run. Those kernel counters are approximate. Pss_File weights file-backed pages by sharing. Private_Dirty can include copy-on-write pages. None of these counters measures reachable JavaScript objects.

The [separate diagnostic](results/guard-route-probe.json) instruments a disposable extraction of the older package. Both arms use the same executable. At the first stored request, the read arm evaluates the live app's routes getter once and logs the count. The control logs zero. Neither constructs the new policy. Require exactly one log entry and validate the responses and counters as above. Repeat eight pairs through 512 requests. The modified executable is unsigned, local and unsuitable for deployment.

## Reproduce

Use the [same local inputs and resource limits](LIVE_GUARD.md#reproduce). Start in compiled-startup with the verified candidate first on PATH. The results below go to a fresh temporary directory.

```bash
set -euo pipefail
bench=$PWD
repo=$HOME/abs/absolutejs
receipts=$repo/.git/local-receipts
tmp=$(mktemp -d)
mkdir "$tmp/source"
git -C "$repo" archive dcb9cebaa4ce10b13b623cb2500b37f8153d0112 | tar -x -C "$tmp/source"
(
    cd "$tmp/source"
    ~/.bvm/versions/1.4.4/bun install --frozen-lockfile --ignore-scripts
    JIT_ONLY=1 bash "$bench/live-guard.sh" "$tmp/out" "$receipts"/3b0a4d3ca936*/absolutejs-*.tgz "$receipts"/dcb9cebaa4ce*/absolutejs-*.tgz
)
taskset -c 0,2 python3 -B guard_memory.py "$tmp/out" >"$tmp/guard-memory.json"
(
    cd "$tmp/source"
    ROUTE_PROBE=1 bash "$bench/live-guard.sh" "$tmp/probe" "$receipts"/3b0a4d3ca936*/absolutejs-*.tgz "$receipts"/dcb9cebaa4ce*/absolutejs-*.tgz
)
taskset -c 0,2 python3 -B guard_memory.py "$tmp/probe" --probe >"$tmp/probe.json"
taskset -c 0,2 python3 -B guard_memory.py "$tmp/out" --early >"$tmp/short.json"
python3 -B guard_memory_stats.py "$tmp/guard-memory.json" "$tmp/probe.json" "$tmp/short.json"
python3 -B -m unittest
```
