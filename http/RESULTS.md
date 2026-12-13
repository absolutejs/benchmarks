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
