# Linux compiled startup, 2026-12-29

WSL2 x64, Bun 1.5.0+absolute.1 (9749a871a), two logical CPUs (0 and 2), 4 GiB memory limit. All 76 timed processes returned the expected dynamic response. [Method and setup](README.md). This is a local diagnostic run with ordinary filesystem caching. No cold disk, Windows, deployment or throughput claim.

## First complete response

Medians in milliseconds from five launches per cell. JIT baseline binaries use the original package CLI. The instrumented copies supply phase breakdowns separately.

| Workload | Fresh JIT | Restart JIT | Standalone AOT | Direct shared | Verified shared |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Mixed islands](results/mixed.json) | 2326 | 970 | 119 | 134 | 498 |
| [CRM contacts](results/crm.json) | 5222 | 2204 | compile panic | unavailable | unavailable |

On a fresh JIT start the TCP socket opened at 103 ms for mixed islands and 208 ms for CRM. Waiting for a successful application response makes the remaining startup work visible.

| Instrumented JIT | Extraction ms | Server import ms | Static setup within import ms |
| --- | ---: | ---: | ---: |
| Mixed, fresh | 1140 | 871 | 444 |
| Mixed, restart | 0.5 | 724 | 398 |
| CRM, fresh | 3345 | 1920 | 1460 |
| CRM, restart | 0.7 | 1744 | 1350 |

The extracted trees contained approximately 13,200 and 39,940 files. Reusing the directory removed almost all extraction time. Static setup remained expensive. This timer includes both static mounting and precompressed asset discovery. Measure those separately before changing traversal or routing.

## Two local experiments

The shared verifier checked a 159 MB runtime and 106 MB program. Switching its SHA-256 input from Node streams to synchronous 1 MiB reads reduced median first response from 498 to 351 ms. All five rounds improved. Runtime check time fell from 207 to 106 ms, program check time from 123 to 66 ms, and the version and ABI subprocess stayed near 11 ms. The CLI runs before the server starts. Scope any synchronous reads to startup and check multi-tenant launch behavior before reuse. The experimental CLI rejected an incorrect pin, a different runtime and a modified program. The package and launcher source are unchanged.

The [CRM directory experiment](results/crm-dirs.json) shared each mkdir promise across extraction workers. Median first response fell from 5573 to 5217 ms with improvements in all four rounds. [Mixed islands](results/mixed-dirs.json) went from 2443 to 2371 ms but improved in only two of four rounds. Keep this result provisional. The remaining cost warrants testing smaller dependency trees with native dependency and dynamic import checks.

## CRM AOT blocker

[Compiler summaries and verifier rejections](results/diagnostics.json).

The unchanged CRM source used the local framework package and Elysia version listed in the build script. Both stock Bun 1.5.0 from @oven/bun-linux-x64 and the patched candidate panicked in Load with `index 66263 in a list of 2`. Their reported peaks were 0.84 and 0.81 GB respectively. The stock phase trace last logged “freeze the library, paths across the projects”. This is a stage marker, not a root cause. A separate patched run splitting the server bundle and rewriting Angular vendor paths across chunks reproduced the same panic. No CRM AOT sample was counted.

To reproduce after the build, run from the disposable build directory with the selected runtime first on PATH. This intentionally exercises a compiler crash. Disable core dumps and keep the trace private. The CLI may remove the stale lock of a failed build on the next run.

```bash
ulimit -c 0
cd crm
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
BUN_JSC_logAOTPhaseTimes=1 BUN_AOT_VERBOSE=1 bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outfile ../crm-output/aot --aot
```

For the optional split diagnostic, run `python3 -B /path/to/compiled-startup/split.py node_modules/@absolutejs/absolute/dist node_modules/@absolutejs/absolute/split` from the same CRM directory, then repeat with `split/cli/index.js` in place of `dist/cli/index.js`. Investigate a reduced compiler reproduction before promoting AOT.
