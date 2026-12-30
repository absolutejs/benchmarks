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

## Follow-up with the signed framework package

[AbsoluteJS a76df54d](https://github.com/absolutejs/absolutejs/commit/a76df54d27a64f06efdc1badfd66a6ca8d815a77) stages AOT payloads under distinct opaque names, reuses directory creation while extracting, omits dependency declarations, declaration maps and TypeScript build info, and reads startup SHA-256 inputs in 1 MiB blocks. The verified package digest is pinned in [build.sh](build.sh). The local executable hashes in the data identify benchmark inputs. The signed package receipt only authenticates the framework archive.

All 50 uninstrumented starts passed the same dynamic response checks on the same Linux candidate and CPU pair. Medians in milliseconds over five rounds, with ordinary OS caching. Fresh means an empty extraction directory. The second JIT launch reused it. Direct shared launches skip verification and are for measurement only.

| Workload | Fresh JIT | Restart JIT | Standalone AOT | Direct shared | Verified shared |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Mixed islands](results/mixed-followup.json) | 2010 | 909 | 134 | 157 | 398 |
| [CRM contacts](results/crm-followup.json) | 4094 | 1774 | 128 | 109 | 426 |

The mixed extraction tree held 10,011 files and CRM held 30,353, about a quarter fewer in each case. Fresh JIT first response fell 14% and 22% respectively. Median fresh JIT RSS sampled 200 ms after the response went from 330 to 320 MiB and 441 to 415 MiB. Restart RSS increased from 212 to 223 MiB and 240 to 244 MiB. These are process samples, not peak memory.

Mixed standalone and direct shared medians rose 15 and 23 ms. Investigate before changing defaults. These are separate runs and the new mixed fixture includes two additional static files. The comparison cannot isolate the effect of each compiler change. Static discovery remains unchanged.

The [three-file reproduction](bun-repro/README.md) triggers the Load panic on stock and patched Bun. The control succeeds on both. Isolating only JavaScript in CRM exposed a second problem with the inferred types of raw HTML and JSON. Isolating every embedded payload fixed both. In isolated containers all three mixed formats passed SSR, browser interaction and hydration, raw HTML and JSON checks, a native addon, WASM, streaming and WebSockets. The verified launcher rejected missing or substituted runtimes, the wrong pin and a modified program, then switched releases and rolled back.

The CRM measurement uses the unchanged 4353fe87 example with the dependency substitutions above. Its six page routes returned 200 on standalone AOT, but its HTMX script was missing and its HTML and HTMX stylesheets referenced a stale URL. The timed contacts endpoint does not exercise those assets. Keep any corrected example results separate.

### Alternating launchers on identical artifacts

In a separate 20-launch comparison, the two signed package CLIs took turns starting the same program with the same pinned manifest and runtime. The new launcher improved first response in all five pairs on each workload. [Mixed](results/mixed-launchers.json) medians fell from 603 to 432 ms and [CRM](results/crm-launchers.json) from 534 to 345 ms. Use these within-run differences to assess launch verification. Absolute times vary between runs. The launcher reads synchronously before starting the server. This does not evaluate concurrent launches in a long-lived host.
