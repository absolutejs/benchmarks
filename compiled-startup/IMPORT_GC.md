# Post-import collection without heap profiling

**Keep automatic collection as the default.** The private-map peak savings survived removal of the heap probes. The hook reduced peak memory in all eight fresh comparisons and 14 of 16 restarts. It offered no reliable first-wave speedup. For a deployment with a tight memory ceiling, test a memory-saving option against the service's latency budget before shipping it.

| Packaging and launch | Peak auto → sync, MiB | Paired change | Sync lower | Wave auto → sync, ms | Paired change | Sync faster |
|---|---:|---:|---:|---:|---:|---:|
| Embedded maps, fresh | 251.96 → 245.55 | −7.44 | 7/8 | 2,906.57 → 2,987.30 | +115.11 | 2/8 |
| Embedded maps, restart | 186.17 → 181.82 | −4.79 | 15/16 | 819.96 → 801.62 | −0.86 | 8/16 |
| Private maps, fresh | 245.51 → 222.27 | −23.36 | 8/8 | 2,370.96 → 2,458.04 | +26.28 | 4/8 |
| Private maps, restart | 200.45 → 175.82 | −24.18 | 14/16 | 734.62 → 754.06 | +33.07 | 5/16 |

Values are medians. Paired changes use sync minus automatic within each comparison before taking the median. All 768 responses passed across 96 launches. The two private build pairs saved 20.87 and 33.09 MiB fresh and 22.30 and 25.17 MiB on restart.

Launch order mattered for latency. In private restart comparisons, sync took 17.01 ms less when automatic went first and 40.44 ms more when sync went first. It still saved 15.83 and 24.92 MiB respectively. These small subgroups cannot isolate a cache effect. Workload variability makes the overall latency delta unsuitable as a fixed cost estimate. Repeated steady-state throughput, other platforms and other applications remain untested.

## Method

The [heap experiment](RESTART_HEAP.md) showed a lower private-map restart peak with explicit collection. We rebuilt two pairs of Linux CRM executables from the same pinned inputs. The only change to the JIT template in a detached compiler copy was this line after the awaited server import.

```js
if (process.env.CRM_HEAP_GC === "sync") Bun.gc(true);
```

Both modes use the same executable. Automatic mode leaves Bun's normal behavior in place. Sync adds one explicit collection before dispatch. There are no heap walks, server log probes, additional awaits, memory sampling loops or idle delays. The independently verified framework package is the input. Its signature does not cover the modified compiler. Each private build separately verifies its executable and map archive against the fixture key.

The [driver](import_gc.py) uses eight rotations of the [mixed CRM wave](FIRST_BURST.md), alternating build pairs. Each rotation exercises both packaging variants. Within a variant, automatic and sync each start in their own empty extraction directory. Each directory is then reused by two new processes, first with the original mode and then with the opposite mode. The driver checks the runtime marker after each restart. Fresh order is balanced within each build, and both modes lead equally often on restarts. A fresh directory does not clear OS caches.

Each packaging variant has eight fresh comparisons and 16 restart comparisons. The server uses CPUs 0 and 2, the driver 4 and 6, sequentially under a combined 4 GiB, two-CPU scope on WSL Linux x64. Peak is wait4 maximum RSS through shutdown. Client time spans the first of eight concurrent requests on established connections through the last complete response body. It includes the effect of blocking before dispatch and excludes TCP setup.

## Reproduce

From compiled-startup follow the [signed benchmark prerequisites](SIGNED_MAPS.md#reproduce). Use a fresh private directory and keep the fixture keys, diagnostics and executables local.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$work" && CRM_RESTART_HEAP=minimal bash "$bench/signed-maps.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B import_gc.py "$work" >"$work/results.json"
python3 -B import_gc.py "$work/results.json"
python3 -B -m unittest
```

Tests check the [committed measurements](results/import-gc.json). Remove the disposable directory after reviewing the aggregates.
