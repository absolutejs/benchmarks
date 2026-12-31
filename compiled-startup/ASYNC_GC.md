# Post-import collection under sustained CRM traffic

**Keep automatic collection.** Both explicit modes reduced restart peaks in all six matched runs. Most of the first-wave saving disappeared under continued traffic. On fresh launches, async raised overall peak memory in four of six comparisons. Neither mode consistently improved throughput or tail latency. The measurements do not support adding a collection hook to production.

### Results

All 249,592 responses passed across 36 launches, including 288 first-wave responses. The table shows median changes from automatic collection, computed within each of six matched comparisons before taking the median. Negative memory and time values favor explicit collection. Positive throughput values favor explicit collection.

| Metric | Fresh async | Fresh sync | Restart async | Restart sync |
|---|---:|---:|---:|---:|
| First-wave peak, MiB | −6.43 | −9.75 | −16.04 | −24.99 |
| Overall peak, MiB | +7.32 | −3.27 | −5.07 | −7.90 |
| End RSS, MiB | +4.36 | +3.97 | −7.03 | −6.48 |
| First wave, ms | +57.48 | +36.08 | +10.07 | +30.15 |
| Requests/s | −4.92 | +2.26 | −16.96 | −0.87 |
| Sustained p95, ms | +0.60 | +0.00 | −0.25 | −0.10 |
| Sustained p99, ms | +0.24 | −0.88 | +0.13 | −0.23 |

Automatic collection had a median overall peak of 324.30 MiB on fresh launches and 286.45 MiB on restarts. Its sustained throughput was 1,766 and 1,819 requests/s respectively. The median per-run p99 was 18.47 and 17.65 ms.

The fresh async peak change ranged from −21.35 to +35.77 MiB. The two builds had median increases of 7.04 and 12.80 MiB. On restarts those same builds saved 5.29 and 4.82 MiB. Async restart throughput changed in opposite directions across builds. Small timing differences here are too variable to justify a speed claim.

## Method

This Linux follow-up to the [minimal hook experiment](IMPORT_GC.md) uses two independently built private-map JIT executables. Each supports three settings on the same binary. Automatic leaves Bun alone. Async calls Bun.gc(false) once immediately after server import. Sync calls Bun.gc(true) at that point. There are no heap probes or explicit calls during the subsequent load.

In the local Bun 1.5.0+absolute.1 source, src/jsc/VirtualMachine.rs calls mimalloc_cleanup(false) before both explicit modes. The async branch calls collect_async(false). The sync branch runs collection synchronously and garbage_collect_from_js also calls mimalloc_cleanup(true) afterward. This experiment compares the complete behaviors. It cannot isolate the effect of that final cleanup or prove when asynchronous work finished.

The [driver](async_gc.py) exercises all six permutations of the modes. Build zero handles permutations 0, 3 and 4 in the recorded order, build one the others. Each mode appears once per position on each build. For each setting an empty runtime directory is followed by a separate process reusing that directory. The runtime marker must retain its inode and modification time. OS page caches remain intact.

- First wave measures eight overlapping requests on established connections, from first send to last complete body. Linux VmHWM is read immediately afterward.
- Eight persistent HTTP clients then issue requests continuously for four seconds each, completing the last cycle. Each cycles through the [eight mixed routes](FIRST_BURST.md) with a different starting offset. Every response is checked. Each client waits for its response before sending the next request. There is no think time or fixed arrival rate.
- Throughput divides successful sustained requests by the interval from the first sustained send to the last body. Per-process p95 and p99 use nearest rank across individual sustained request durations. The first wave is excluded. These are local closed-loop client measurements, including scheduling effects.
- Overall peak is wait4 maximum RSS through shutdown, including startup. End RSS is read just after sustained traffic. Servers run one at a time on CPUs 0 and 2, clients on 4 and 6, within one 4 GiB and two-CPU quota on WSL Linux x64. This short burst does not establish long-term memory retention or production capacity.

## Reproduce

Use the pinned [signed benchmark prerequisites](SIGNED_MAPS.md#reproduce) from compiled-startup within the same scope. The probe detaches the compiler from the package cache before modifying its template. The signed package is the input. Test executables and their map archives are separately verified using a disposable key.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$work" && CRM_RESTART_HEAP=async bash "$bench/signed-maps.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B async_gc.py "$work" >"$work/results.json"
python3 -B async_gc.py "$work/results.json"
python3 -B -m unittest
```

Tests validate the [committed aggregates](results/async-gc.json). Keep all binaries, diagnostics and signing keys private. Remove the temporary directory after reviewing the measurements.
