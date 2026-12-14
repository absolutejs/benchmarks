# JSON API baseline, December 13, 2026

[Accepted run](https://github.com/absolutejs/benchmarks/actions/runs/49162362101)
on an Intel Xeon 6975P-C GitHub VM, commit
[`fa433d5`](https://github.com/absolutejs/benchmarks/commit/fa433d53f028499efb9db0e414879c09b92026e9).
Bun 1.4.4, Elysia 2.0.0-rc.1, AbsoluteJS 0.20.0-beta.498 and its
pinned Compute 0.1.0 dependency. The route does no worker computation.
Two clients shared eight connections. Maximum measured CPU usage of either
client was 71.3% of one logical CPU. See [method](README.md) and
[raw samples](results/49162362101.json).

AbsoluteJS handled 26.5% fewer requests per second than bare Elysia on this
small dynamic handler. All four blocks measured higher server CPU cost with
AbsoluteJS. The paired median difference was 2.32 µs per request. The
throughput ranges across blocks were 144,121–157,276 for Elysia and
105,742–119,690 for AbsoluteJS. The raw Bun and Elysia ranges overlap.
The figures are specific to the host, request shape and load. They do not
predict the relative performance of rendering, database calls or heavy jobs.

| Configuration | Req/s | p50 µs | p95 µs | p99 µs | Server CPU µs/req | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| bun | 150,782 | 43 | 91.5 | 127.5 | 6.59 | 48.7 |
| elysia | 156,362 | 42 | 87 | 120 | 6.36 | 49.3 |
| absolute | 114,914 | 55 | 116.5 | 174.5 | 8.64 | 79.4 |
| omit-request-context | 119,654 | 53 | 112 | 161.5 | 8.34 | 79.2 |
| omit-cache-tags | 120,924 | 51.5 | 111.5 | 165 | 8.25 | 79.7 |
| omit-form-action-runtime | 116,306 | 54.5 | 115 | 174.5 | 8.57 | 79.3 |

| AbsoluteJS minus variant | Median CPU µs/req | Four-block range |
|---|---:|---:|
| bun | +2.06 | +1.77 to +2.70 |
| elysia | +2.32 | +1.93 to +2.50 |
| omit-cache-tags | +0.26 | +0.18 to +1.40 |
| omit-form-action-runtime | -0.02 | -0.07 to +0.79 |
| omit-request-context | +0.12 | +0.04 to +1.11 |

The largest consistent reduction among the three individual omissions came
from skipping the cache-tag emitter. The next experiment should preserve
its pre-render behavior and test a synchronous early return on ordinary
requests. Request context was also directionally consistent. The form-action
result changed sign, so these measurements provide little guidance for that
hook. The mechanisms interact. The profile leaves much of the overall cost
unexplained.

## Excluded runs

The [local profile](results/local.rejected.json) failed contention, pressure
and spread checks. The [single-client run](results/49161780559.rejected.json)
hit client saturation. The [first two-client run](results/49162135508.rejected.json)
exceeded the throughput spread limit on two modes. These are retained for
audit and excluded from the tables. The accepted two-client rerun used
identical code and thresholds on a fresh VM. One accepted host provides
a starting point for follow-up measurements.

## Response hooks in 0.20.0-beta.499

[Candidate dd741e4](https://github.com/absolutejs/absolutejs/commit/dd741e49c87e993616bdef5df7a79f09c0c4f626)
keeps ordinary cache-tag handling synchronous and skips empty cookie queues.
[Harness 05d780c](https://github.com/absolutejs/benchmarks/commit/05d780c)
compared the packed candidate with npm beta.498 on each VM. Both used all
middleware, Bun 1.4.4, Elysia 2.0.0-rc.1, two clients and eight connections.

| CPU and raw samples | beta.498 req/s | beta.499 req/s | Change | Paired CPU saved in µs/req (median, range) | Median peak MiB before → after |
|---|---:|---:|---:|---:|---:|
| [EPYC 9V74](results/49164580244.json) | 75,825 | 78,843 | +4.0% | 0.49 (0.27–1.03) | 75.55 → 75.50 |
| [EPYC 7763](results/49164808357.json) | 46,526 | 50,196 | +7.9% | 1.28 (0.61–2.17) | 70.9 → 70.8 |

[First run](https://github.com/absolutejs/benchmarks/actions/runs/49164580244)
and [replication](https://github.com/absolutejs/benchmarks/actions/runs/49164808357)
passed the same acceptance checks. CPU cost fell in all 16 pairs. Compare
throughput medians within each row. The earlier bare Elysia run used a
different host, so these results cannot quantify the remaining gap. This
tiny JSON route measures framework overhead and makes no prediction about
database queries, rendering or worker workloads.

## December 14 baseline on 0.20.0-beta.501

[Run 49285263042](https://github.com/absolutejs/benchmarks/actions/runs/49285263042)
used [371c5c9](https://github.com/absolutejs/benchmarks/commit/371c5c9) on a
Xeon 6975P-C with Bun 1.4.4, Elysia 2.0.0-rc.1, two clients and eight
connections. [Raw data](results/49285263042.json) passed all checks.
The [earlier run](results/49284886384.rejected.json) exceeded the 20%
throughput spread limit for Elysia and was excluded.

| Configuration | Median req/s | p95 µs | Server CPU µs/req | Median peak MiB |
|---|---:|---:|---:|---:|
| Bun | 153,092.5 | 89.5 | 6.50 | 45.2 |
| Elysia | 160,824 | 84 | 6.19 | 45.8 |
| AbsoluteJS | 123,548 | 108 | 8.04 | 75.7 |

AbsoluteJS served 23.2% fewer requests per second than Elysia. The paired
median additional CPU cost was 1.86 µs per request (1.70–3.11 µs). Removing
request context, cache tags or form actions individually produced mixed
signs across blocks. These measurements do not isolate a single cause.

## Asset handling and request storage in 0.20.0-beta.502

[Candidate 26d75e1](https://github.com/absolutejs/absolutejs/commit/26d75e16bc4cc4539806eb0b3e934a4b8a5cdeef)
skips URL parsing for plain responses without a cache policy, omits an
empty precompressed file lookup and reuses the shared request storage.
Both runners used the full stack with Bun 1.4.4 and Elysia 2.0.0-rc.1,
two clients and eight connections. The asset manifest was empty.
Each row compares eight pairs on the same VM.

| CPU and samples | beta.501 req/s | beta.502 req/s | Change | Paired CPU saved in µs/req (median and range) | p95 µs before → after |
|---|---:|---:|---:|---:|---:|
| [Xeon 6975P-C](results/49286518265.json) | 128,292 | 136,692 | +6.5% | 0.49 (0.45–0.62) | 103.5 → 96.5 |
| [EPYC 7763](results/49286908410.json) | 50,961 | 55,546 | +9.0% | 1.64 (1.05–2.17) | 277.5 → 253 |

[First run](https://github.com/absolutejs/benchmarks/actions/runs/49286518265)
and [replication](https://github.com/absolutejs/benchmarks/actions/runs/49286908410)
passed all checks. CPU cost fell in every pair. This measures the combined
change on a simple JSON API. A build with compressed assets still installs
the lookup hook. Use a fresh profile to compare beta.502 with bare Elysia.

## Published beta.502 versus Elysia

[Accepted profile](https://github.com/absolutejs/benchmarks/actions/runs/49290576590)
using [40275b4](https://github.com/absolutejs/benchmarks/commit/40275b4),
the npm package, Bun 1.4.4, Elysia 2.0.0-rc.1, a Xeon 6975P-C, two clients
and eight connections. [Raw samples](results/49290576590.json).

| Stack | Median req/s | p95 µs | Server CPU µs/req | Median peak MiB |
|---|---:|---:|---:|---:|
| Bun | 157,002 | 86.5 | 6.35 | 45.2 |
| Elysia | 162,975 | 83 | 6.12 | 45.8 |
| AbsoluteJS | 135,562 | 98 | 7.35 | 74.4 |

The remaining throughput gap was 16.8% on this JSON handler. The paired
median CPU difference was 1.25 µs per request (1.23–1.87). Omitting request
context, cache tags and form action handling individually saved a median
+0.01, +0.01 and −0.02 µs respectively. Each range crossed zero.
Use the paired package comparisons above for the release effect because
separate profiles ran on different VMs. The
[first attempt](results/49289781955.rejected.json) exceeded the 20% spread
limit for the form action omission and the
[second attempt](results/49290179868.rejected.json) exceeded it for Bun and
the cache tag omission. Both runs were excluded in full.
