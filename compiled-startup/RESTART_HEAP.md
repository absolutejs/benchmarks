# Linux CRM restart heap and allocator measurements

**Keep automatic collection as the default.** The private build's higher restart peak tracks a temporary increase in memory committed by mimalloc. At response completion the private build had a slightly smaller JavaScriptCore heap and fewer currently allocated mimalloc bytes than the default build. The experiment shows sensitivity to collection timing. It does not establish which allocator paths caused the increase or identify a redundant allocation to remove.

### Automatic collection

| Memory, MiB | Default JIT | Private maps | Paired change |
|---|---:|---:|---:|
| Process peak | 185.62 | 199.79 | +13.55 |
| RSS at import completion | 181.39 | 148.56 | −32.51 |
| RSS at eighth response | 185.22 | 199.79 | +13.69 |
| JSC heap size at eighth response | 39.41 | 38.37 | −1.02 |
| mimalloc allocated at eighth response | 134.35 | 133.42 | −0.95 |
| mimalloc committed at eighth response | 154.03 | 170.03 | +15.75 |
| mimalloc committed after idle | 149.59 | 148.50 | −0.97 |
| RSS after idle | 177.17 | 174.80 | −2.09 |

The gap opened between module import and return of the eighth response. Private mimalloc commitment rose by a median 52.09 MiB between dispatch and the eighth response and fell 21.88 MiB by the idle sample. The corresponding changes for default JIT were −1.09 and −4.44 MiB. The measurements are medians over 16 matched comparisons. Changes use within-pair differences.

### Forcing collection after import

| Change from automatic to synchronous collection | Default JIT | Private maps |
|---|---:|---:|
| Peak RSS | −4.00 MiB | −24.22 MiB |
| Import completion to dispatch | +18.74 ms | +77.30 ms |
| First eight requests through last body | +16.25 ms | +0.95 ms |

All 16 private comparisons showed lower peaks, with median reductions of 17.96 and 24.41 MiB in the two build pairs. Only eight showed a faster first wave. The interval before dispatch includes probe work and any runtime activity during collection. In the private arm the cumulative mimalloc allocation counter advanced by 37.84 MiB during that interval with synchronous collection versus 0.05 MiB with automatic collection. Work shifted earlier. The peak reduction alone cannot tell us whether the same improvement would hold without the probes. Validate a minimal collection hook without heap walks on both fresh and reused launches before considering any change.

All 544 HTTP responses passed across four priming launches and 64 measured restarts. All four binaries used identical probe code.

## Method

The [unmodified restart benchmark](RESTART_RSS.md) found a transient increase in anonymous RSS. This diagnostic run uses two additional pairs of CRM builds with the same pinned [signed package and runtime inputs](SIGNED_MAPS.md). A [temporary compiler probe](restart_heap_probe.py) detaches the compiler from the install cache before editing its JIT template. The package signature covers the original input. The resulting executables contain diagnostic code. Private builds separately sign and verify their diagnostic archive and executable hashes with a disposable fixture key.

One initial launch per binary populates its own runtime directory. Each of eight route rotations per build runs both packaging variants with automatic collection and with one explicit synchronous Bun.gc(true) after the server import resolves and before dispatch. These runs reuse the same binaries and rotate both orderings. Each process starts from a new working directory, checks eight overlapping responses and verifies the runtime marker after shutdown. Sampling uses the [same Linux memory measurements](RESTART_RSS.md#method), with a 650 ms post-request wait so the idle callback can finish.

The [driver](restart_heap.py) captures seven server checkpoints. They span setup just before Bun.serve, the start and end of runtime materialization, completion of server import, the point after the optional collection, return of the eighth response object and a timer scheduled 500 ms later. The client measures through the last response body. Counters come from the pinned Bun sources in src/jsc/modules/BunJSCModule.h and src/jsc/bindings/BunProcess.cpp.

- JavaScriptCore heapSize and heapCapacity come from bun:jsc heapStats(). The heapUsed value in process.memoryUsage() reflects the latest collection, falling back to allocated block size.
- The same heapStats() call reports mimalloc allocated and committed bytes. Neither measures all native allocations. Commit and RSS can differ. JavaScriptCore, native allocator, external and resident bytes can overlap. Do not sum them.
- Heap walks, logging and the extra await can affect collection timing. Use within-run comparisons. This experiment does not measure production latency or sustained retention.

## Reproduce

Use the [signed benchmark setup](SIGNED_MAPS.md#reproduce) with a new private directory, inside the same 4 GiB and two-CPU scope. From compiled-startup run these commands instead of the normal build and timing steps.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$work" && CRM_RESTART_HEAP=1 bash "$bench/signed-maps.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B restart_heap.py "$work" >"$work/heap.json"
python3 -B restart_heap.py "$work/heap.json"
python3 -B -m unittest
```

The tests check the [committed measurements](results/restart-heap.json). Remove the disposable directory after reviewing the aggregates. Keep all executable and diagnostic files private.
