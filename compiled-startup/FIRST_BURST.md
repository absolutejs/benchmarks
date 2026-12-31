# Concurrent first requests and CRM peak memory on Linux

See the [CRM initialization profile](CRM_INIT.md) for runtime extraction and module load timings.

Both AOT formats finished the first wave sooner and reached a lower process peak RSS than JIT in every matched round. For eight concurrent mixed requests the standalone AOT median was 86.69 ms and 98.79 MiB, compared with 1,995.54 ms and 287.57 MiB for JIT. This measures a listening server receiving its first HTTP traffic. It excludes process startup through listen, shared-runtime verification and the production network.

## Results

Medians across six launches per cell. First and last are times from the earliest client start until the first and last response body finishes. Warm is the per-process median wave duration over the last 128 documents, then the median across launches. The first high-water mark is read immediately after the first wave. Peak covers process launch through shutdown. Idle is resident memory 0.5 s after closing the clients. All memory columns use MiB.

| Workload | Mode | First ms | Last ms | Warm ms | First high-water | Peak | Idle |
|---|---|---:|---:|---:|---:|---:|---:|
| Single stored | JIT | 1,836.84 | 1,836.84 | 0.63 | 239.71 | 247.41 | 224.28 |
| | Standalone AOT | 61.95 | 61.95 | 0.54 | 86.91 | 87.02 | 79.43 |
| | Shared AOT | 82.95 | 82.95 | 0.66 | 87.16 | 87.30 | 79.87 |
| Eight stored | JIT | 1,821.74 | 1,822.72 | 2.47 | 230.80 | 249.77 | 224.89 |
| | Standalone AOT | 68.83 | 69.71 | 2.34 | 86.94 | 87.22 | 81.35 |
| | Shared AOT | 76.30 | 78.40 | 2.28 | 87.14 | 87.21 | 81.99 |
| Eight mixed | JIT | 1,848.82 | 1,995.54 | 7.48 | 257.61 | 287.57 | 281.54 |
| | Standalone AOT | 72.94 | 86.69 | 4.04 | 97.37 | 98.79 | 92.37 |
| | Shared AOT | 77.26 | 97.32 | 4.67 | 97.36 | 100.00 | 92.75 |

Eight stored clients had similar peaks to one stored client. The mixed workload also exercises dynamic framework rendering and the API. Its higher peak cannot be attributed to concurrency alone. Across mixed pairs the standalone AOT peak was lower by a median 189.19 MiB and shared AOT by 187.57 MiB. These are process RSS values including shared mappings. They do not estimate incremental physical memory for multiple tenants.

## Should JIT force a collection?

Keep automatic collection. In the [separate diagnostic](results/first-burst-gc.json) the same instrumented JIT executable either leaves collection alone or calls Bun.gc(true) once after computing the live policy. A log marker confirms the selected branch ran exactly once per process. Compare within each of six matched rounds, alternating order. Use this build only for the paired comparison.

| Eight clients | Change in first wave completion | Peak RSS change | Lower peak pairs | Idle RSS change |
|---|---:|---:|---:|---:|
| Stored | +104.16 ms | +1.66 MiB | 2/6 | −5.13 MiB |
| Mixed | +24.92 ms | −15.09 MiB | 6/6 | −14.65 MiB |

These are median paired changes from automatic to forced collection. The mixed memory saving held in every pair, but the first wave was slower in four of six. Stored traffic saw a slower first wave in five pairs and no consistent peak saving. Prioritize understanding JIT initialization before adding a collection option.

## Method

All 78 launches passed, covering 39,936 HTTP responses. Every concurrent first wave had overlapping client request intervals. These tests cover local HTTP delivery, without browser hydration or a Windows run.

Linux x64 under WSL, Bun 1.5.0+absolute.1, Elysia 2.0.0-rc.13. Build the CRM from examples be13ab95 with the verified AbsoluteJS dcb9ceba package. Add explicit prerendering for /html and /htmx. Check that both stored files exist without guard markers. Use fresh source copies, the same dependencies, and sequential JIT and paired AOT builds. Compare the standalone executables with the shared program loaded directly by the pinned runtime. Check program, runtime and standalone AOT hashes against the build manifest.

Each process starts in a new directory with a fresh asset archive. Use one server on CPUs 0 and 2 and a client driver on CPUs 4 and 6 in a combined two-CPU, 4 GiB scope. Establish connections before the first HTTP request. For simultaneous waves release all eight client threads from a barrier. Validate that all client request intervals overlap in the first wave. Single traffic alternates HTML and HTMX. Eight stored clients use four of each. Eight mixed clients request one each of HTML, HTMX, React, Vue, Svelte and Angular, plus two recent contacts reads. Validate every status, CRM form markers and static titles or the empty contact list and numeric cursor. This checks HTTP delivery only.

Run 512 requests per process. Shuffle workload order per round and rotate or reverse format order. Capture Linux VmHWM, VmRSS, RssAnon and RssFile in KiB at the recorded checkpoints. The lifetime peak uses wait4 ru_maxrss for the server process alone. Kernel counters are approximate and can differ slightly between reads. In the primary run the largest amount by which a checkpoint high-water mark exceeded the final counter was 276 KiB. Timings in the [primary data](results/first-burst.json) use nanoseconds. First-wave arrays store start and finish offsets per client in rotated path order.

## Reproduce

Use a disposable directory on Linux with Python 3.11+, taskset, the local candidate first on PATH and the prior verified package archive. Run within a systemd scope with MemoryMax=4G and CPUQuota=200%. Start in compiled-startup.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/dcb9cebaa4ce10b13b623cb2500b37f8153d0112/*.tgz)
(cd "$work" && bash "$bench/first-burst.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B first_burst.py "$work" >"$work/primary.json"
(cd "$work" && bash "$bench/first-burst-gc.sh")
taskset -c 4,6 python3 -B first_burst.py "$work" --probe >"$work/probe.json"
python3 -B first_burst_stats.py "$work/primary.json" "$work/probe.json"
python3 -B -m unittest
```

The package receipt authenticates the framework archive. The local executables and timing data are unsigned. Only benchmark code and measurements are included here. The builds start from the example's lockfile and use bun add to install the pinned archive and Elysia, so transitive resolution may change on a future run.
