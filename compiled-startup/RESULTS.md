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

## Isolating JIT static route registration

[Baseline a76df54d](https://github.com/absolutejs/absolutejs/commit/a76df54d27a64f06efdc1badfd66a6ca8d815a77) → [candidate 5725b6f8](https://github.com/absolutejs/absolutejs/commit/5725b6f8571eedd91f4adad4bbd65be7d1ad2a65). Both variants ran in alternating order on the same WSL2 x64 host, Bun 1.5.0+absolute.1, CPUs 0 and 2, in a 4 GiB scope. The four rounds include a new extraction directory and a restart using the same directory. All 32 launches returned the expected dynamic response.

Each cell shows baseline → candidate medians. The last column counts rounds where the candidate gave the first complete response sooner.

| Workload | Static mount ms | Compression discovery ms | First response ms | RSS MiB | Faster rounds |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Mixed islands](results/mixed-static.json), fresh | 338.5 → 60.2 | 25.7 → 6.1 | 3669.9 → 2802.5 | 311.1 → 300.4 | 4/4 |
| [Mixed islands](results/mixed-static.json), restart | 346.1 → 66.2 | 30.1 → 17.2 | 1605.7 → 1213.9 | 218.2 → 211.6 | 4/4 |
| [CRM contacts](results/crm-static.json), fresh | 991.9 → 100.2 | 55.6 → 5.0 | 6905.2 → 5719.5 | 416.2 → 377.8 | 4/4 |
| [CRM contacts](results/crm-static.json), restart | 1151.1 → 91.2 | 80.8 → 6.3 | 2314.7 → 1262.1 | 244.2 → 214.4 | 4/4 |

Route registration dominated the two measured phases. The candidate tells the static plugin to ignore the extracted root dependency tree before registering routes. The plugin still enumerates file paths. The precompressed asset walk skips that directory entirely. Runtime imports still use the extracted dependencies. These changes do not reduce the amount extracted.

The phase timers measure separate awaits inside server startup. RSS is a process sample 200 ms after the response. Absolute times varied from earlier runs, including work outside the measured phases. Compare within this run and avoid attributing the entire response delta to static mounting. No cold-disk, Windows, throughput or AOT speed claim.

Separate checks found the Vue and Svelte package manifests on disk in both JIT applications and verified HTTP 404 for each manifest on the candidate. The uninstrumented signed framework package passed the mixed browser suite on JIT and both AOT formats, including native addon, WASM, streaming, hydration and exact HTML and JSON checks. See the [reproduction steps](README.md#jit-static-route-registration-and-compression-discovery).

The separate route probe also logged an Angular server-side relative fetch error on both versions of the original CRM fixture despite HTTP 200. The timed contacts endpoint does not render Angular. A [separate example change](https://github.com/absolutejs/examples/commit/742b64680ff865c087745f46ef9bb953cd55a985) passed standalone JIT SSR, Chromium polling and lead submission without this error. It was excluded from the timed comparison.

## Matched AOT comparison

The earlier 15 ms standalone and 23 ms shared increases did not repeat consistently. The same mixed application built with the same assets produced a standalone median of about 184 ms on both the original and current revisions. The shared median was lower on the current revision. Keep the Bun worker workaround.

[First pass](results/mixed-aot-paired.json) and [repeat](results/mixed-aot-repeat.json) used one set of executables, two CPUs and the same local Linux runtime. Each pass ran 12 complete rounds in balanced order with fresh extraction directories. All 144 first responses contained the four expected server-rendered counters. The columns below give first-response medians in milliseconds. Shared uses the runtime directly and excludes launcher verification.

| Framework | Standalone pass 1 | Pass 2 | Both | Shared pass 1 | Pass 2 | Both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Original](https://github.com/absolutejs/absolutejs/commit/393efd1d1d281cab775a6faa883d5027cba0b884) | 198.5 | 175.6 | 184.4 | 196.5 | 183.5 | 191.0 |
| [Separate asset paths](https://github.com/absolutejs/absolutejs/commit/a76df54d27a64f06efdc1badfd66a6ca8d815a77) | 198.4 | 172.2 | 179.2 | 196.3 | 165.0 | 181.7 |
| [Static route filtering](https://github.com/absolutejs/absolutejs/commit/5725b6f8571eedd91f4adad4bbd65be7d1ad2a65) | 206.3 | 165.1 | 184.3 | 178.5 | 165.5 | 168.8 |

Within rounds, current beat original in 17/24 standalone and 18/24 direct shared launches. Median paired changes were −5.8 and −8.8 ms. The direction of the standalone median difference flipped between passes. These results describe this host and fixture, with ordinary OS caching and no independent rebuilds between passes. They do not establish a general speedup. Median sampled resident memory was 110.4 → 113.3 MiB standalone and 110.5 → 109.3 MiB shared.

All 15 application input hashes matched. Original and separate-path output trees matched except for the generated island signing key. The static filtering version also changed the server bundle. In both later builds the executable was 253,237,616 bytes versus 264,509,808 originally, and the shared program was 94,262,597 versus 105,535,270. That saves about 10.75 MiB in either format. No runtime binary was uploaded. See the [matched build and launch commands](README.md#matched-aot-and-jit-compiler-comparisons).

## JIT dependency packing

On the same mixed site, [packing small private dependencies](https://github.com/absolutejs/absolutejs/commit/7ec75915c5a45b06cc54c9522f590040e4bd5ca6) reduced the standalone JIT executable from 259,205,488 to 208,456,048 bytes. That saves 48.4 MiB (19.6%). The runtime still writes the individual dependency files. This change leaves the AOT path alone.

The [paired run](results/mixed-jit-paired.json) checks the source tree and the final restart directory for each version. The input dependency trees matched. All 9,715 packed output files matched their sources by path and SHA-256. The [previous compiler](https://github.com/absolutejs/absolutejs/commit/5725b6f8571eedd91f4adad4bbd65be7d1ad2a65) wrote the same 81-byte JavaScript stub in place of seven files under `debug`, including LICENSE and package.json. The comparison accepts only that known stub at those paths on the baseline. Packing bypasses the stub plugin for these files. Raw paths outside the packed blocks still need separate review. The timing comparison includes this difference in extraction behavior.

[Four separate clean builds](results/mixed-jit-builds.txt) list run number, revision label, seconds, maximum RSS in KiB and executable bytes. The baseline took 18.11 and 20.00 seconds with 775 and 814 MiB peak RSS. Packed builds took 16.87 and 19.79 seconds with 948 and 807 MiB peak RSS. Budget for potentially higher compiler memory. Two builds per version cannot establish a compile-time improvement. The single build times in the paired JSON include a different warmup sequence and are excluded here.

Each cell below is the median of six launches. The two versions alternated order between rounds. A fresh launch used an empty extraction directory with ordinary filesystem caching. Each restart reused the preceding launch's directory. Memory is sampled 200 ms after the first complete response, including the process high-water mark up to that point.

| Cache | First response before → packed (ms) | RSS before → packed (MiB) | Peak RSS before → packed (MiB) | Packed faster |
| --- | ---: | ---: | ---: | ---: |
| Fresh | 1,847.7 → 1,383.1 | 300.8 → 243.6 | 316.0 → 248.3 | 6/6 |
| Restart | 751.0 → 771.6 | 209.9 → 210.0 | 236.3 → 233.3 | 3/6 |

The median paired change was −525.9 ms fresh and +35.2 ms on restart. This supports a fresh-start benefit on this fixture. Restart performance remains inconclusive. The measurements cover the full first request, including server initialization and rendering, so the difference cannot be attributed entirely to extraction.

## Concurrent startup and compiler memory

The [framework change](https://github.com/absolutejs/absolutejs/commit/26dc1059362dd4fa580209221547593a10c9a659) scopes the debug stub to the bare package name in both compile and start. A bundle test checked the CommonJS default export and compared raw imports for LICENSE, package.json, index.js and a similarly named package. JIT and AOT now extract into private sibling directories. A successful rename publishes a complete runtime. Competing processes discard their own trees and check the winning cache. A hard kill can leave an unused temporary directory. Concurrent first starts still spend CPU and disk space extracting multiple copies.

The [clean JIT builds and launches](results/mixed-parallel.json) use a mixed fixture with 17 matching input hashes, including the opaque HTML and JSON files. The baseline is [7ec75915](https://github.com/absolutejs/absolutejs/commit/7ec75915c5a45b06cc54c9522f590040e4bd5ca6). Each binary measured 208,484,720 bytes. Two builds before the change took 10.23 and 11.35 seconds with peak RSS of 757 and 1,198 MiB. The two after took 11.76 and 11.43 seconds with peaks of 979 and 1,196 MiB. The baseline ran first. Neither a whole-build memory reduction nor a speedup is established by these samples.

All 15 dynamic responses included all four server-rendered counters. In each mode the monitor saw three overlapping staging directories, one published cache with an unchanged ready marker, no leftover staging directories, and zero staging during concurrent restarts. All 9,715 JIT dependency paths and hashes matched the source tree. Separate Docker checks passed for JIT, standalone AOT and direct shared AOT. Windows, crash cleanup, high launch counts and the PAAS wrapper remain outside this test.

[Isolated dependency packing](results/packing-memory.txt) ran four times per revision in balanced order on the same dependency tree. Reading directly into the reusable buffer reduced median process peak RSS from 99.5 to 92.5 MiB and median preparation time from 212.4 to 192.2 ms. Each sample grouped 9,401 of 9,715 files. The block membership and compressed payload digest matched across all eight runs. These small samples describe this fixture and host.

[Stage traces](results/compile-memory.json) from one extra build per revision locate the overall peak late in the asset build. The process high-water mark rose from 927 to 1,197 MiB during the Angular client vendor bundle interval on the baseline and from 911 to 1,222 MiB on the candidate. Neither peak increased through dependency packing or executable generation. Overlapping tasks can contribute to these process-wide counters. Profile Angular client bundling and retained compiler state next. See the [reproduction steps](README.md#concurrent-extraction-and-compiler-memory).

## Angular compiler memory

The [framework change](https://github.com/absolutejs/absolutejs/commit/452ed0e6dced2c23134f3ed115f133b1c843d6c3) asks Bun to collect unused objects before Angular creates each uncached TypeScript program and before parallel production vendor bundling. A cache hit returns before the first checkpoint. Angular's HMR transpiler bypasses both. Neither checkpoint changes Angular's cache contents or bundle options.

### Diagnostic builds

[Eight instrumented builds](results/angular-memory.json) explored the previous [compiler](https://github.com/absolutejs/absolutejs/commit/26dc1059362dd4fa580209221547593a10c9a659). The first baseline reached 1,223 MiB while the client and server vendor bundles overlapped. Its second run peaked at 896 MiB. Angular had already compiled a page and an island in separate programs before bundling. In one run with collection only before bundling, JavaScriptCore heap size fell from 292 to 68 MiB and process RSS from 748 to 299 MiB. This indicates reclaimable memory between phases. It does not identify individual retained objects or establish a leak.

| Instrumented variant | Peak RSS per build (MiB) |
| --- | ---: |
| Baseline | 1,223, 896 |
| Collect before vendor bundles | 704, 816 |
| Sequential vendor bundles | 698 |
| Sequential bundles and collection before bundling | 697 |
| Collect before uncached compilation and before parallel bundling | 692, 673 |

The sequential variants had only one sample each. Both checkpoints together kept the peaks low with the original parallel schedule, so that schedule stays in place. The [reproduction instructions](README.md#angular-compiler-and-vendor-memory) separate the diagnostic copies from the verified packages.

### Verified package comparison

Six fresh mixed-site JIT builds used the two unmodified packages on Linux x64 WSL2 with local Bun 1.5.0+absolute.1. Application inputs and the complete Angular vendor tree matched across all fourteen builds. The sequence was baseline, candidate, candidate, baseline, baseline, candidate. No filesystem cache flush was attempted.

| Metric | 26dc1059 | 452ed0e6 |
| --- | ---: | ---: |
| Peak RSS per build (MiB) | 1,027.6 / 916.1 / 691.2 | 705.3 / 700.7 / 696.9 |
| Median peak RSS (MiB) | 916.1 | 700.7 |
| Median RSS at second Angular compilation start (MiB) | 558.1 | 293.3 |
| Median RSS at client vendor start (MiB) | 727.7 | 298.0 |
| CLI time per build (s) | 13.29 / 12.22 / 11.62 | 13.01 / 12.31 / 12.28 |
| Median CLI time (s) | 12.22 | 12.31 |

Median peak RSS fell by 215.3 MiB (23.5%). One baseline sample used slightly less memory than the lowest candidate. The small sample supports lower, more consistent peaks on this site. The 0.09 s median time increase is small relative to run-to-run variation. These numbers cover clean builds on this host. Larger applications, warm caches and Windows remain unmeasured.

A separate comparison of the first baseline and candidate build directories showed differences in the diagnostic trace, generated island signing key and server bundle. The candidate server bundle contains two copies of the Angular AOT compilation call site. Investigate which imports bring the build code into the runtime and whether it is needed before changing bundle contents. A textual match alone does not show that the compiler runs when serving requests.

## Production server entry

The [previous package](https://github.com/absolutejs/absolutejs/commit/452ed0e6dced2c23134f3ed115f133b1c843d6c3) already contained flattened modules when the CLI bundled a user server. The source-path filters could no longer intercept them. Two imports brought in the Angular AOT compilation path.

- The package root retained development startup, module serving and file watching. These lead to the rebuild pipeline, including Angular compilation and vendor bundling.
- The Angular page handler imported the whole compiler namespace to render a raw TypeScript page. It needs the JIT compiler for that fallback.

[The production package entry](https://github.com/absolutejs/absolutejs/compare/452ed0e6dced2c23134f3ed115f133b1c843d6c3...21ad466c30d82790c6130ab4a4f833ecd35d3d31) resolves the development guards while packaging the framework. The CLI requests this entry for server bundling with the absolute-production condition. Default imports keep runtime environment checks. Angular handlers import a JIT-only re-export and are built separately from the public build API. Building the handlers alongside that API retained the AOT implementation even with the narrower import.

[Six paired rounds](results/runtime-entry.json) used signed local packages on Linux x64 WSL2, two CPUs and Bun 1.5.0+absolute.1. Both builds used the same 17 fixture inputs. The Angular vendor trees matched byte for byte. Both JIT extraction inventories matched the same 9,715 original dependency files. Client asset identifiers changed, so the complete output trees differ. No binary was uploaded.

| Artifact | Previous bytes | Candidate bytes | Change |
| --- | ---: | ---: | ---: |
| Server before final inline map | 7,520,859 | 5,244,130 | −30.3% |
| Server including map | 27,547,035 | 20,001,730 | −27.4% |
| Linux JIT executable | 208,501,104 | 206,342,512 | −1.0% |
| Compressed npm package | 15,615,978 | 16,574,594 | +6.1% |

The npm package now ships the extra production entry and its source map alongside the development-capable entry. All 24 launches returned the four expected server-rendered counters. The table gives medians per version. RSS is sampled 200 ms after the first complete response along with the process high-water mark up to that point.

| JIT launch | First response (ms) | RSS (MiB) | Peak RSS (MiB) | Candidate faster |
| --- | ---: | ---: | ---: | ---: |
| Empty extraction directory | 1,184.8 → 1,013.3 | 249.2 → 237.8 | 275.6 → 261.3 | 5/6 |
| Reused directory | 544.9 → 518.9 | 197.0 → 185.8 | 211.2 → 213.4 | 3/6 |

Median within-round changes were −133.5 ms fresh and −2.8 ms on restart. Fresh launch improved on this fixture. Restart timing is inconclusive and restart peak RSS increased slightly. The same two binaries were reused, with normal filesystem caching. No AOT timing, Windows or larger-site improvement is inferred. See [reproduction instructions](README.md#production-server-entry).

The signed candidate passed the Docker browser checks in JIT, standalone AOT and direct shared AOT. A separate absolute start build served the mixed route without either Angular build label. The packaged Angular server handler rendered a raw TypeScript page with interpolation under Bun 1.4.4 and 1.5.0+absolute.1. Both raw-page runs logged that the optional Domino adapter patch was skipped.

## Six-framework production matrix and CRM comparison

The Linux x64 WSL2 run used Bun 1.5.0+absolute.1 with two CPUs. Both framework package signatures and exact source revisions were verified before testing. The [candidate](https://github.com/absolutejs/absolutejs/commit/21ad466c30d82790c6130ab4a4f833ecd35d3d31) passed 113 tests across 19 integration suites. These include six framework hot reload suites, simultaneous edits, island updates, server rendering, browser navigation, localization, hydration and 15 executable tests. The latter include source removal, copied apps, old Vue tabs across four releases, dependency pressure and Docker isolation. No Ember suite was selected.

React, Vue, Svelte and Angular also passed standalone and direct shared AOT checks in offline containers. Each served a dynamic page, an API response and nonempty script assets. HTML and HTMX are exercised in the six-page CRM application. See the [matrix record](results/production-matrix.json) and [reproduction steps](README.md#six-framework-production-matrix-and-crm-comparison).

### Larger application

The [paired comparison](results/crm-production.json) holds the [corrected in-memory CRM example](https://github.com/absolutejs/examples/commit/859677f56bd6f1636516c5aa550e720e3df08a07) and application dependencies fixed. The [baseline](https://github.com/absolutejs/absolutejs/commit/a76df54d27a64f06efdc1badfd66a6ca8d815a77) already contains the Bun worker workaround and separate AOT asset paths. Subsequent changes include static route filtering, dependency blocks, atomic extraction, Angular compiler memory management and the production entry. These measurements cover the combined changes. Earlier CRM profiles used another application revision and are excluded here.

Each revision had one clean build per compiler. AOT produced both artifacts together. Peak RSS is the maximum reported by GNU time for the build, excluding any sum across concurrent processes.

| Build | Baseline time | Candidate time | Baseline peak RSS | Candidate peak RSS |
|---|---:|---:|---:|---:|
| JIT | 48.78 s | 29.95 s | 1,146 MiB | 765 MiB |
| AOT pair | 136.77 s | 90.74 s | 1,221 MiB | 1,089 MiB |

| Output | Baseline MiB | Candidate MiB | Reduction |
|---|---:|---:|---:|
| JIT standalone | 314.0 | 217.9 | 30.6% |
| AOT standalone | 250.7 | 232.4 | 7.3% |
| Shared AOT program | 99.1 | 80.8 | 18.5% |
| JIT server.js | 27.8 | 17.8 | 36.0% |

The JIT extraction audit found 28,356 candidate dependency files, all byte-identical to their build sources. Of 30,126 baseline files, seven debug files contained a stub and both React DOM legacy browser server files contained the literal `[object Object]`. The audit records only those exact baseline substitutions and fails on any candidate mismatch. The two Angular compiler markers in the baseline server bundle disappeared in the candidate.

### First successful contacts response

Four paired rounds measured process creation through the first valid empty contacts response. Each cell shows baseline → candidate medians. RSS and peak RSS come from Linux process status 200 ms after that response. Shared AOT excludes launcher verification. Each fresh run used an empty home with ordinary OS file caching.

| Mode | Response ms | RSS MiB | Peak MiB | Candidate faster |
|---|---:|---:|---:|---:|
| Fresh JIT | 3806.6 → 1887.1 | 421.1 → 244.9 | 439.6 → 251.0 | 4/4 |
| Restart JIT | 1433.8 → 427.7 | 228.7 → 171.2 | 271.5 → 185.4 | 4/4 |
| Standalone AOT | 103.4 → 108.7 | 106.4 → 101.5 | 107.4 → 103.0 | 1/4 |
| Direct shared AOT | 101.5 → 94.8 | 102.1 → 100.2 | 103.0 → 101.2 | 3/4 |

The JIT improvement held in every pair. Standalone AOT was slower in three pairs, with a median paired increase of 10.1 ms. Four samples per cell are too few to establish a sustained AOT regression or improvement. Browser workflows ran separately. The API timings alone cannot establish application compatibility.

### CRM browser release blockers

Both revisions yielded the same browser outcomes. Each cell covers server HTML, CSS, client initialization, a lead POST and a visible contact without reloading. The first failed assertion stops that page's check. Angular's browser success in compiled modes coexists with a server error.

| Page | absolute start | JIT | Standalone AOT | Direct shared AOT |
|---|---|---|---|---|
| React | CSS timeout | CSS timeout | CSS timeout | CSS timeout |
| Vue | Pass | Contact missing | Contact missing | Contact missing |
| Svelte | CSS timeout | CSS missing, effect_orphan | CSS missing, effect_orphan | CSS missing, effect_orphan |
| Angular | Server exited | Browser pass, SSR error | Browser pass, SSR error | Browser pass, SSR error |
| HTML | Pass | Pass | Pass | Pass |
| HTMX | Pass | Pass | Pass | Pass |

**Compiled Vue and Svelte**. Both builds produced the same asset graph ID. Generated indexes under `.absolutejs/generated` reference unversioned vendors, while the page chunks use graph-prefixed imports. The [graph filter](https://github.com/absolutejs/absolutejs/blob/21ad466c30d82790c6130ab4a4f833ecd35d3d31/src/build/compiledClientGraph.ts) skips dot directories. In a shared AOT browser trace the Vue form sent empty values despite filled inputs. Svelte raised `effect_orphan`. Rewriting only those two indexes' vendor imports to the matching graph URLs in Playwright restored both submissions and rendered contacts. That probe skipped CSS and did not change the binaries. A production fix should keep generated client entries and chunks on one runtime URL while continuing to exclude private and server files.

**Separate page issues**. The Svelte example receives a CSS path but its component never emits a stylesheet link. On the shared candidate React returned the link in HTML, reported hydration error #418 and removed the link. The form worked when checked separately. Angular invokes a relative fetch in ngOnInit during SSR. The compiled server logged an unhandled rejection and continued. The start server exited with code 1. Running Angular last isolated that failure from HTML and HTMX.

Keep the default change on hold until the real browser cases and server logs are clean. The isolated framework checks exercise a smaller application and do not cover this failure pattern.

## CRM production regression

The [framework change](https://github.com/absolutejs/absolutejs/commit/f8206aee450ea104b01c6e218eb2146c59b2f00c) includes generated browser indexes named in the manifest in the same compiled graph as page chunks. Server modules, dot directories beneath those indexes and unlisted scripts stay excluded. The [CRM changes](https://github.com/absolutejs/examples/commit/be13ab9574ec20b685b433862b3e23967d026728) use a complete React document, a Svelte head link and the existing Angular browser-only polling guard.

All **24 browser workflows passed** on Linux x64 WSL2 with local Bun 1.5.0+absolute.1. Chromium exercised React, Vue, Svelte, Angular, HTML and HTMX under start, JIT, standalone AOT and direct shared AOT. The checks included server HTML, applied styles, the lead request payload, rendered contact and no document reload. The compiled Vue and Svelte pages each used a single versioned vendor prefix. No browser rewrite was active. The servers logged no unhandled rejection or invalid relative fetch. The root route redirects, so compilation produced no prerendered pages. These are runtime rendering checks.

The framework passed 113 tests across 19 integration suites, including Vue tabs spanning four compiled releases, plus eight offline AOT checks. Both Bun 1.4.4 and the patched runtime passed the ten client graph unit tests. The example's pinned dependencies passed a separate build and typecheck. The [run record](results/crm-fixed.json) includes artifact digests and single builds for reproducibility. This run did not repeat the startup comparison or evaluate Windows. See the [reproduction steps](README.md#crm-production-regression).

The example omits the optional Svelte prop checker. A separate disposable copy with the framework's svelte2tsx 0.7.52 also passed the candidate typecheck with server-side Svelte props enabled. The original CRM lockfile remains unchanged.

## CRM warm builds and standalone AOT repeat

On Linux x64 WSL2 with Bun 1.5.0+absolute.1, the [baseline](https://github.com/absolutejs/absolutejs/commit/a76df54d27a64f06efdc1badfd66a6ca8d815a77) and [fixed framework](https://github.com/absolutejs/absolutejs/commit/f8206aee450ea104b01c6e218eb2146c59b2f00c) compiled the [same CRM](https://github.com/absolutejs/examples/commit/be13ab9574ec20b685b433862b3e23967d026728) with Elysia 2.0.0-rc.1. Both used two logical CPUs, two build workers, a 3 GiB memory pressure threshold and a 4 GiB scope limit. The same machine also rebuilt the original comparison separately. The three npm archives were checked against signed receipts and their source trees, proof hashes and diagnostic hashes. See the [reproduction instructions](README.md#crm-warm-builds-and-standalone-aot-repeat) and [measurements](results/crm-warm.json).

### Clean build, unchanged rebuild and one edit

Each cell shows baseline → fixed. The clean application has no existing output. The unchanged rebuild retains project caches and output files. The edited rebuild changes one shared TypeScript string used by multiple pages. Each row represents one build per version, so the wall times are directional. Peak RSS is GNU time's process maximum, excluding any sum across simultaneous workers. CPU time combines user and system seconds. The final stage is the CLI's rounded time from entrypoint generation through executable creation.

| Mode | State | Wall seconds | Peak RSS MiB | CPU seconds | Assets seconds | Final stage seconds |
|---|---|---:|---:|---:|---:|---:|
| JIT | Clean | 22.44 → 14.77 | 1257 → 782 | 25.89 → 21.94 | 8.20 → 7.61 | 3.06 → 1.85 |
| JIT | Unchanged | 11.89 → 13.67 | 1178 → 665 | 14.93 → 13.79 | 3.20 → 2.70 | 2.30 → 1.62 |
| JIT | Edited | 13.76 → 12.78 | 1187 → 765 | 18.77 → 18.21 | 4.92 → 5.71 | 2.85 → 1.55 |
| AOT pair | Clean | 84.66 → 58.56 | 1287 → 1055 | 143.08 → 100.50 | 6.72 → 6.97 | 75 → 48.68 |
| AOT pair | Unchanged | 73.73 → 53.57 | 1126 → 973 | 122.97 → 90.75 | 3.03 → 2.32 | 67 → 48.29 |
| AOT pair | Edited | 73.17 → 63.44 | 1257 → 1028 | 122.83 → 108.90 | 5.21 → 4.87 | 65 → 55.76 |

The candidate lowered peak RSS in every case. Its unchanged AOT rebuild saved 4.65 seconds in assets relative to its own clean build, while the final stage saved only 0.39 seconds. The [pair builder](https://github.com/absolutejs/absolutejs/blob/f8206aee450ea104b01c6e218eb2146c59b2f00c/src/cli/compileAot.ts) invokes Bun twice, first embedding the runtime and then emitting the shared program. Both calls still run on unchanged input. Together with entrypoint generation and packaging, that stage accounts for 90% of the candidate's unchanged rebuild. The edited AOT build took longer than the candidate's clean build. Do not extrapolate unchanged-build savings to typical edits.

The highest-value follow-up for repeated identical builds is to measure verified reuse of the complete output pair. Include the source, resolved dependencies, generated inputs, target, configuration, toolchain, native assets, private diagnostics and both output digests in the reuse decision. The observed hashes differ across clean and unchanged AOT outputs, so equal source alone is insufficient. A changed input must invalidate reuse.

### Standalone startup across 144 matched pairs

The earlier four-pair comparison showed a 10.1 ms median paired slowdown. The historical group below rebuilds those [earlier sources](https://github.com/absolutejs/examples/commit/859677f56bd6f1636516c5aa550e720e3df08a07) with a76df54d and [21ad466c](https://github.com/absolutejs/absolutejs/commit/21ad466c30d82790c6130ab4a4f833ecd35d3d31). The original executables were discarded. The rebuilt files differ slightly in size. The two current groups compare a76df54d and f8206aee on the corrected CRM. All 288 launches returned a valid empty contacts response. Warm describes the compiler's project state. Every server launch used a fresh home with ordinary filesystem caching.

| Group | Median response ms | Median paired change ms | 95% interval ms | Faster pairs | p95 ms | Median peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|
| Historical | 97.49 → 99.96 | +4.00 | −0.69 to +10.91 | 17/48 | 127.07 → 185.29 | 106.05 → 101.58 |
| Current clean | 99.04 → 100.49 | +2.64 | −1.90 to +4.71 | 20/48 | 129.00 → 134.28 | 101.68 → 98.89 |
| Current unchanged | 102.97 → 99.59 | +0.99 | −2.24 to +4.40 | 22/48 | 152.38 → 151.09 | 105.84 → 98.62 |

Paired changes subtract the baseline within each round before taking the median. Independent column medians can move in the opposite direction. Each interval uses the 17th and 32nd ordered differences out of 48, a sign-based interval assuming independent pairs. These are single-machine estimates from repeated launches of one build per cell. Shared host conditions and binary layout can affect them. The historical p95 is sensitive to three candidate responses over 180 ms. Its median paired difference was +8.29 ms when the baseline launched first and +0.20 ms in reverse order.

The earlier 10 ms difference did not hold at that magnitude on the corrected CRM. All response intervals include zero, so a smaller regression remains possible. The newer binary used less peak process RSS in all 144 pairs. The probe reads the Linux high-water mark 200 ms after the first response.

**Readiness merits a separate check.** Median paired time to TCP connection increased by 1.36, 1.43 and 1.42 ms respectively. Only the current unchanged group had a TCP interval above zero (+0.61 to +3.31 ms). Median differences from connection to response were +2.03, +0.44 and −1.53 ms. The harness polls at approximately 1 ms and these phase comparisons are exploratory. Profile process startup to socket binding across independent builds before attributing the difference to the runtime or application.

### Unchanged JIT follow-up

The first unchanged JIT result was 1.78 seconds slower despite a 1.14 second CPU saving. To check it, the same two warmed project trees were returned to the original compile path after the edit, then rebuilt four times each without changing inputs. The [four pairs](results/crm-jit-repeat.json) alternated which revision built first.

| Metric | Baseline median | Fixed median | Median paired change |
|---|---:|---:|---:|
| Wall time | 14.53 s | 11.47 s | −1.84 s |
| CPU time | 16.72 s | 14.57 s | −2.03 s |
| Peak process RSS | 1157 MiB | 638 MiB | −519 MiB |
| Asset stage | 3.03 s | 3.18 s | +0.01 s |
| Final stage | 2.81 s | 2.00 s | −0.80 s |

Wall time changed by +1.22, −1.69, −1.99 and −4.43 seconds. The initial wall-time regression was inconsistent. Memory fell in every pair. These four additional pairs use the edited source and already warm caches. The initial unchanged build remains separate. Across the 18 current outputs and eight extra JIT executables, all 78 server-rendered page checks returned the expected tagline and form, including the source change on every edited build.

## CRM time to listen, 2026-12-30

Two independent builds per revision compared a76df54d with f8206aee on Linux
x64. Each archive setting used the same four executables, with 40 alternating
pairs per build comparison and 320 validated launches overall. The retained run
followed the fresh run and excluded four seed launches. Times are milliseconds
from process launch to successful listen. Intervals use a two-sided sign test
with nominal coverage of at least 95% for independent pairs.

| Archive | Pair | Before median | After median | Median paired change (interval) |
| --- | --- | ---: | ---: | ---: |
| Fresh | 1 | 33.03 | 35.93 | +2.40 (+1.13 to +3.85) |
| Fresh | 2 | 32.72 | 35.35 | +3.17 (+2.34 to +3.68) |
| Retained | 1 | 17.44 | 17.87 | −0.33 (−0.99 to +0.63) |
| Retained | 2 | 16.44 | 17.28 | +0.36 (−0.34 to +1.02) |

With fresh archives the extra time falls between the loader constructor and
successful bind (+2.41 and +3.07 ms). Bind to listen changed by less than
0.03 ms in either comparison. The browser graph grew from 49 to 53 paths.
The server awaits archive writes before binding, and retaining the archive
removed the clear difference. This implicates initial asset population.
Separate run order, host load and filesystem caches limit attribution to any
specific write. First complete response changes were noisier (+2.16 and
+3.21 ms fresh, +0.54 and +1.69 ms retained). These measurements predate
the local reuse option.

## Local AOT reuse, 2026-12-30

Installed the signed AbsoluteJS package from 63bf76e5 in CRM be13ab95 on
WSL2 x64 with patched Bun 1.5.0+absolute.1. One sequential run used two CPUs,
a 4 GiB limit and the same dedicated local key. GNU time measured the full CLI.

| Build | Seconds | Peak RSS (KiB) | Verified hit |
| --- | ---: | ---: | --- |
| initial | 69.83 | 1110108 | no |
| repeat1 | 9.53 | 637184 | yes |
| repeat2 | 9.65 | 634468 | yes |
| repeat3 | 9.59 | 635352 | yes |
| edited | 79.40 | 1064352 | no |

The three unchanged runs took a median 9.59 s. Their median peak
RSS was 635352 KiB. All four output digests matched the initial build. Changing
the shared tagline forced both native builds and changed all four digests.
The initial run includes cold work. This comparison does not isolate the
incremental cost of signing or predict performance for other projects.

After the last hit and again after editing, both standalone and direct shared
programs passed the six browser workflows (React, Vue, Svelte, Angular, HTML
and HTMX). HTTP checks confirmed the expected tagline and form on React, Vue
and Svelte. CRM rendered on demand with zero prerendered pages. These local
observations are separate from the signed npm package receipt. See
[output digests and measurements](results/crm-reuse.json).

## Batched archive writes, 2026-12-30

CRM be13ab95, WSL2 x64, patched Bun 1.5.0+absolute.1, two logical CPUs
and a 4 GiB cap. One signed package per revision and one standalone build
per package. Both executables were 243,677,552 bytes. Version 63bf76e5
created each directory and wrote each file in sequence. Version b291a57f
let Bun create parents during writes and staged at most four files at a time.

We seeded one retained archive per build, then interleaved 40 pairs per
archive setting, balancing the order of settings and revisions in blocks of
four rounds. All 160 timed API responses passed. After each launch, the
harness verified the graph size and SHA-256 of all 53 files against the same
reference. Time starts before process launch. First response includes the
complete body. The Linux process high-water RSS was read immediately afterward.
Intervals use the paired sign method above.

| Archive | Metric | Before median | After median | Median paired change (interval) |
| --- | --- | ---: | ---: | ---: |
| Fresh | Listen, ms | 34.19 | 25.12 | −8.97 (−10.23 to −7.84) |
| Fresh | First response, ms | 109.66 | 96.49 | −11.58 (−13.65 to −7.70) |
| Fresh | Peak RSS, KiB | 103552 | 105338 | +1782 (+1672 to +2044) |
| Retained | Listen, ms | 16.33 | 15.97 | −0.66 (−1.15 to +0.14) |
| Retained | First response, ms | 85.12 | 83.41 | −1.45 (−4.72 to +1.78) |
| Retained | Peak RSS, KiB | 103460 | 105488 | +1888 (+1740 to +2292) |

Fresh median time to listen fell by about 27%. Retained timings remain
inconclusive. The peak RSS increase also appeared when staging was skipped,
so these builds cannot isolate its cause. This single-host comparison does
not estimate variation between independent builds or sustained memory use.
See [launch data](results/archive.json).

## Static pages and a native worker, 2026-12-30

The signed b291a57f package compiled two static HTML pages and a Compute
worker loading a C library linked to a sibling shared object. Each runtime
check started in an empty directory with the original project relocated.
Standalone and direct shared programs served both pages and returned the
expected native answer. Only the build had access to the content path
through its environment. The fixture uses a thread worker on Linux glibc.
It does not cover Rust, process workers or Windows.

| Input | CLI seconds | Peak RSS (KiB) | Native answer | Page text |
| --- | ---: | ---: | ---: | --- |
| Initial | 22.67 | 531204 | 49 | first |
| Unchanged | 2.27 | 222988 | 49 | first |
| Sibling library changed | 21.20 | 539784 | 50 | first |
| Content changed outside project | 20.37 | 533604 | 50 | updated |
| Timed revalidation enabled | 20.96 | 533244 | 50 | updated |
| Timed revalidation repeated | 20.41 | 539888 | 50 | updated |

One unchanged build reused the standalone, shared program, manifest and
signature byte for byte. Changing only the native dependency or the rendered
content caused a miss. With a 60-second revalidation interval, both builds
kept the page timestamps and the second timestamp advanced. Both rebuilt the
pair. The test checks timestamp preservation at build time. It does not wait
for a live page refresh. Timings are single observations per step. See
[build digests and measurements](results/native-reuse.json).

## CRM sustained load and idle memory, 2026-12-30

Linux x64 WSL2 with patched Bun 1.5.0+absolute.1 (9749a871a). CRM be13ab95
uses an in-memory contact list. The three modes use the same signed npm
package [b291a57f](https://github.com/absolutejs/absolutejs/commit/b291a57f3661cf9ebda860c18c9c455c9f1e37ad).
Shared AOT uses the matching runtime and program directly. The npm receipt
covers the package. These local measurements are separate observations.
See the [raw samples and executable hashes](results/crm-load.json).

### Throughput and response latency

1,030,678 measured responses passed validation. The browser workflow ran separately.
Three new server processes per mode ran in rotating order with a fresh home
and archive. Each process handled one API probe, then eight persistent
connections with one outstanding request each. Each phase warmed for 1.5 s
before measurement. The API ran for 6 s, the mixed SSR phase for 12 s, and
HTML/HTMX for 4 s in that order. Bun ran on CPUs 0 and 2, the Go 1.22.2
client on 4 and 6. A 4 GiB cgroup covered the run.

Rows give median requests per second and range across the three runs.
Latency values are medians of per-run nearest-rank percentiles measured
through the last byte, including loopback and queue time. Server CPU is
estimated from Linux process ticks. The client used at most
0.64 of two cores in a measured phase.

| Workload | Format | Req/s (range) | p50 ms | p95 ms | p99 ms | CPU µs/req |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| API | JIT | 14,065 (11,336–14,290) | 0.531 | 0.842 | 1.340 | 43.4 |
| API | Standalone AOT | 12,097 (11,681–13,887) | 0.600 | 1.051 | 1.607 | 56.6 |
| API | Shared AOT | 11,239 (10,340–15,421) | 0.645 | 1.145 | 1.771 | 59.0 |
| SSR | JIT | 1,329 (1,272–1,360) | 5.206 | 13.100 | 18.995 | 926.0 |
| SSR | Standalone AOT | 1,340 (1,067–1,674) | 5.208 | 12.945 | 17.422 | 755.8 |
| SSR | Shared AOT | 1,298 (1,115–1,753) | 5.590 | 12.397 | 16.161 | 783.7 |
| HTML / HTMX | JIT | 5,543 (4,715–5,731) | 1.246 | 2.658 | 4.988 | 205.6 |
| HTML / HTMX | Standalone AOT | 6,668 (4,145–6,905) | 1.096 | 1.994 | 2.982 | 166.4 |
| HTML / HTMX | Shared AOT | 5,126 (4,023–6,594) | 1.362 | 2.864 | 4.616 | 209.1 |

Per-route p95 during the mixed SSR phase, in milliseconds. Each connection
cycles through all four pages, so each route shares the server with the others.

| Route | JIT | Standalone AOT | Shared AOT |
| --- | ---: | ---: | ---: |
| /react | 9.894 | 10.172 | 10.546 |
| /vue | 13.979 | 13.470 | 12.667 |
| /svelte | 14.184 | 13.831 | 12.732 |
| /angular | 12.795 | 12.821 | 13.051 |

### Server memory

Median process RSS in MiB one second after the initial API call, the Linux
high-water mark over the run, then RSS and anonymous memory three seconds
after load stopped. Idle CPU is the total CPU time in that last three-second
window at tick resolution. PSS and per-phase values are in the raw data.

| Format | Initial | Peak | After load | Anonymous after load | Idle CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| JIT | 235.7 | 392.5 | 294.9 | 171.7 | 10 |
| Standalone AOT | 98.1 | 123.5 | 107.6 | 19.5 | 20 |
| Shared AOT | 97.0 | 122.6 | 106.7 | 20.8 | 10 |

### Investigating the earlier archive RSS increase

Two independent standalone AOT builds per revision used the same inputs.
Each binary was 243,677,552 bytes. There were eight launches per build and
archive state, plus four seed launches. Each cell below is the median paired
change in KiB from 63bf76e5 to b291a57f over 16 pairs per state. Positive means
the newer executable used more. The RSS components come from Linux smaps.
Their medians need not sum to the median total. The two builds and this one
host limit how far the differences generalize.

| Archive | Snapshot | Total RSS | Executable mappings | Anonymous | Peak so far |
| --- | --- | ---: | ---: | ---: | ---: |
| fresh | TCP ready | +506 | +334 | -26 | -550 |
| fresh | First API response | +1026 | +1046 | -32 | +1026 |
| fresh | 350 ms later | +808 | +1046 | -58 | +1060 |
| retained | TCP ready | +252 | +216 | -6 | +332 |
| retained | First API response | +762 | +966 | -194 | +762 |
| retained | 350 ms later | +1150 | +966 | +26 | +824 |

A [separate fresh-archive pass](results/crm-mappings.json) measured the same
four binaries after the first API response. Each build pair ran eight times
in alternating order. The ELF `.bun` offset separates the runtime from the
appended payload. Code means executable mappings, data means all remaining
mappings of the same file. These are resident pages, including any pages
faulted in with their neighbors.

| Paired RSS difference, KiB | Runtime code | Runtime data | Payload code | Payload data |
| --- | ---: | ---: | ---: | ---: |
| Pair 1 | +736 | +0 | -4 | -256 |
| Pair 2 | +8 | +64 | -76 | +400 |

The earlier 1.8 MiB increase was smaller in the new builds. First-response
RSS increased by about 1.0 MiB fresh and 0.7 MiB retained. Most of that
difference tracked executable residency. Anonymous memory did not increase
at that point. Each binary had the same file size. The follow-up shows
different contributions across the two pairs. It does not identify a single
segment or establish that the batched writes caused the change. Retained
launches skip those writes. This is a comparison of two AOT revisions,
separate from the much larger memory difference between JIT and AOT.

### What the comparison supports

On this CRM, median standalone AOT peak RSS was 69% lower than JIT.
The reduction held across all three rounds. All 18 Chromium lead workflows
passed across React, Vue, Svelte, Angular, HTML and HTMX after the load run.
The app rendered on request with zero prerendered pages. The load test
measures HTTP latency, including transport and queueing. It cannot isolate
framework render time. These short windows do not establish long-term
memory stability or production capacity.

The standalone AOT API median was 14% lower in requests per second and its
p95 was 25% higher. It trailed JIT in two of three rounds. Standalone AOT
SSR throughput changed by −16%, +23% and +1% relative to the JIT run in
each round. The median across rounds hides this variation. Keep the JIT
default while investigating the API result and repeating on a dedicated host.

### Alternating standalone SSR repeat

The [SSR-only repeat](results/crm-ssr-pairs.json) used the same two standalone
executables and eight adjacent pairs, reversing launch order each pair.
Each new process served one API probe, warmed up for 1.5 s and ran the mixed
SSR phase for 6 s. All 125,564 measured responses passed validation.
The last column is the median of paired AOT minus JIT differences with the
two-sided sign interval. For eight pairs the conservative interval spans the
observed minimum and maximum. Repeated runs of the same binaries on one WSL2
host may share load and filesystem effects.

| Metric | JIT median | AOT median | Paired change (interval) |
| --- | ---: | ---: | ---: |
| req/s | 1121.44 | 1259.60 | +161.27 (-314.99 to +500.05) |
| p95 ms | 15.61 | 13.51 | -2.69 (-6.14 to +3.07) |
| p99 ms | 21.85 | 17.74 | -5.03 (-11.19 to +2.21) |
| CPU us/req | 1145.53 | 806.65 | -360.37 (-536.32 to +16.56) |

Standalone AOT served more requests in seven of eight pairs. Its p95 was
lower in seven pairs. Both intervals include zero. The short repeat favors
AOT directionally, but the size and even the direction of the difference
varied. The most consistent finding across the experiments is lower memory.

## Linux CRM API isolation, 2026-12-30

The previous comparison used three rotating runs per format. This repeat
compares adjacent standalone JIT and AOT processes. All 4,704,851 timed
responses passed the checks. See [per-process samples and binary hashes](results/api-pairs.json).

The same WSL2 x64 host used patched Bun 1.5.0+absolute.1 (9749a871a),
Elysia 2.0.0-rc.1 and the signed AbsoluteJS package from b291a57f.
The receipt covers the npm package. The benchmark results are separate.
The server used logical CPUs 0 and 2 and the Go client used 4 and 6 under a
4 GiB cap. Eight persistent connections sent one request at a time each.
Maximum sampled client CPU usage was approximately 0.72 of two cores.
Median host CPU pressure was 6.8% during warm-up and measurement.
Other activity on the host and VM scheduling can affect pairs.

Each configuration had eight adjacent pairs. We reversed which mode
started each pair on alternate rounds and rotated the configuration order.
The API ran for 6 s in the CRM and 3 s for each control after 1.5 s warm-up.
A separate probe verified JSON, the empty HTMX response, and the plugin
switch where applicable. All timed requests used JSON on
`GET /api/recent-contacts`. The driver validated the empty list and
integer timestamp on every response.

The Bun control calls an async handler after matching the method and URL.
The bare Elysia server dispatches to that same handler. Both use Bun's
production build with the corresponding compilation mode. The minimal
AbsoluteJS application installs the same route through the AbsoluteJS
compiler. Plugin on and off use the **same executable** for each mode,
with only the registration switch changed. Both still call prepare and
networking. The unmodified [CRM example](https://github.com/absolutejs/examples/tree/be13ab9574ec20b685b433862b3e23967d026728/crm)
adds the local entity store, mapping and sorting, framework routes and
Elysia response serialization. Cross-application differences include
bundling and response handling. Only the plugin switch holds the binary fixed.

### HTTP results

Rates and p95 response times are medians of the eight per-process values.
The change columns use the median of within-pair percentages, AOT relative
to JIT. Their sign intervals span the minimum and maximum at eight pairs
and assume independent pairs. Each executable was built once. These runs
do not measure build-to-build variation.

| Server | JIT req/s | AOT req/s | Rate change (interval) | AOT wins | JIT p95 µs | AOT p95 µs | p95 change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full CRM | 16,298 | 14,651 | -11.3% (-24.2 to -4.0%) | 0/8 | 731 | 839 | +17.5% |
| AbsoluteJS plugin on | 16,844 | 14,619 | -13.3% (-21.6 to -9.9%) | 0/8 | 702 | 844 | +21.3% |
| AbsoluteJS plugin off | 17,491 | 16,761 | -6.6% (-26.5 to +2.0%) | 1/8 | 670 | 707 | +4.7% |
| Elysia | 17,962 | 17,493 | -1.4% (-11.1 to +20.7%) | 3/8 | 634 | 659 | +1.6% |
| Bun | 18,397 | 18,523 | +3.1% (-7.8 to +12.8%) | 5/8 | 622 | 618 | -0.9% |

Process CPU time comes from Linux ticks, divided by measured request count.
The final columns split paired throughput changes by launch order.

| Server | JIT CPU µs/req | AOT CPU µs/req | CPU change (interval) | JIT first | AOT first |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full CRM | 32.9 | 38.7 | +21.2% (+8.7 to +44.9%) | -11.3% | -9.7% |
| AbsoluteJS plugin on | 30.4 | 38.9 | +30.3% (+15.4 to +60.5%) | -14.3% | -12.6% |
| AbsoluteJS plugin off | 26.9 | 29.2 | +11.1% (-5.3 to +55.2%) | -3.6% | -7.4% |
| Elysia | 23.4 | 26.0 | +6.3% (-16.6 to +20.0%) | +3.9% | -2.9% |
| Bun | 23.8 | 23.6 | -3.0% (-10.3 to +17.3%) | +4.8% | -4.4% |

Throughput was lower and p95 was higher with AOT in all eight CRM pairs.
Both effects also occurred in all eight pairs of the minimal plugin-enabled
app, which has no CRM store or framework pages. With the plugin off, p95
was higher in all eight pairs, but the median penalty was smaller. Bare
Bun and Elysia changed direction across pairs. This reproduces the issue
without CRM business logic and points toward the compiled request path.
The direct Bun and Elysia controls use a different bundling path, so they
cannot isolate a compiler defect.

### Direct dispatch diagnostic

The [in-process samples](results/api-dispatch.json) use a diagnostic copy
of the minimal app's generated server JavaScript. Each mode has one new
executable. Each process warms up for 100,000 calls and times 60,000 calls,
creating a Request and parsing and checking the JSON on each call. The
same eight-pair order reversal applies. The timed loop excludes sockets
and process startup. It includes the loop's own JavaScript cost. These
numbers cannot be subtracted from the HTTP results.

The handler case calls the async response function directly. Routes uses
the Elysia route collection. The app cases call the assembled app with
registration on or off. The fallback model adds a URL parse, page and
asset lookups, decoding and a resolved fetch promise. It is an approximation
of the compiled dynamic path, with empty lookup tables. The omission cases
remove one named plugin at a time from the full app without the fallback
model. Each omission was checked at registration.

| Case | JIT CPU µs/call | AOT CPU µs/call | Paired CPU change µs | Paired CPU change (interval) |
| --- | ---: | ---: | ---: | ---: |
| Handler | 1.10 | 0.76 | -0.32 | -29.3% (-33.1 to -27.2%) |
| Routes | 1.61 | 1.44 | -0.16 | -9.7% (-13.8 to +1.8%) |
| App, plugin on | 3.15 | 6.01 | +2.83 | +89.6% (+85.5 to +99.8%) |
| App, plugin off | 1.58 | 1.46 | -0.13 | -8.0% (-32.0 to -0.7%) |
| Fallback model, plugin on | 4.21 | 7.01 | +2.79 | +66.4% (+53.3 to +76.6%) |
| Fallback model, plugin off | 2.38 | 2.43 | +0.09 | +3.8% (-2.3 to +14.1%) |
| Omit request-context | 2.92 | 5.57 | +2.64 | +91.3% (+80.9 to +101.1%) |
| Omit cache-tags | 3.16 | 5.93 | +2.78 | +87.0% (+82.3 to +94.7%) |
| Omit form-action-runtime | 2.72 | 5.16 | +2.45 | +91.7% (+83.5 to +106.7%) |

Elapsed time per call, including the common request creation and response
validation loop. CPU time above sums threads and may exceed elapsed time.

| Case | JIT µs/call | AOT µs/call | Paired change µs | Paired change (interval) |
| --- | ---: | ---: | ---: | ---: |
| Handler | 1.01 | 0.76 | -0.22 | -22.5% (-28.0 to -18.8%) |
| Routes | 1.39 | 1.46 | +0.07 | +4.7% (-0.6 to +20.1%) |
| App, plugin on | 3.04 | 6.01 | +2.95 | +97.2% (+91.7 to +108.4%) |
| App, plugin off | 1.37 | 1.46 | +0.09 | +6.3% (-21.9 to +14.0%) |
| Fallback model, plugin on | 4.10 | 7.04 | +2.94 | +71.8% (+57.4 to +82.0%) |
| Fallback model, plugin off | 2.28 | 2.43 | +0.19 | +8.4% (+1.9 to +18.9%) |
| Omit request-context | 2.81 | 5.57 | +2.75 | +98.3% (+88.0 to +109.4%) |
| Omit cache-tags | 3.04 | 5.93 | +2.90 | +94.1% (+91.2 to +103.1%) |
| Omit form-action-runtime | 2.60 | 5.16 | +2.58 | +100.0% (+92.9 to +115.6%) |

### Interpretation

The direct handler was faster with AOT. The assembled app with the plugin
off was close in elapsed time. With the plugin enabled, the median paired
AOT penalty rose to 2.95 µs per call. Adding the fallback model left it
at 2.94 µs. Individually omitting request context, cache tags or form action
handling left gaps of 2.58–2.90 µs. No single tested omission explained
the slowdown. The extra work appears chiefly when the runtime plugin and
its hooks are composed into the app. A smaller difference remains in the
HTTP results with the plugin disabled.

The [short pilot](results/api-dispatch-pilot.json) warmed up for only
3,000 calls and measured 12,000. JIT process CPU exceeded elapsed time by
a large margin on the full app, consistent with concurrent work. Its CPU
ranking reversed after the longer warm-up. Use the longer run for the
direct comparison. The two passes use separately built binaries.

The results support profiling the generated Elysia request and response
hooks together, including their async transitions. They do not identify
a specific Bun defect or justify removing functionality. Keep JIT as the
default pending an optimization tested against the same controls and a
repeat on a dedicated host.

## Linux 404 hook and API dispatch

The [candidate](https://github.com/absolutejs/absolutejs/commit/e85f4c56c5a5c50267b9cbc67cd27364aaa57350)
moves the same `instanceof NotFound` guard into a global error hook that
destructures `error` and `request`. Elysia 2.0.0-rc.1 wraps class-specific
handlers in a function that forwards the entire context. That prevents
it from inferring which fields the route actually needs.

Bun's opt-in `--explain=json` flagged URL access and request-context
lookups in the prebundle. Those compile-time diagnostics give no call
counts. [Tracing](results/api-hooks-trace.json) Elysia's runtime generator on the successful contacts
route revealed a separate cost. The original handler contained eager
query, header and cookie assignments, an after-response microtask and
stream handling branches. All six markers disappeared with the change.
The trace checks generated code. It does not imply that a JSON response
actually used a stream branch.

The production regression test observed one header snapshot on the
original request-only route and zero after the change. A second route
still read the expected header, query value and cookie. All 34 focused
tests passed. The CRM browser workflow passed on React, Vue, Svelte,
Angular, HTML and HTMX across standalone JIT, standalone AOT and shared
AOT (18 checks). The CRM root rendered on demand in both builds.

### Paired measurements

[Raw measurements](results/api-hooks.json) and
[reproduction steps](README.md#comparing-the-404-hook-on-linux).
Both revisions use the preceding pinned CRM source and Linux x64 Bun
1.5.0+absolute.1. The package baseline is `b291a57f`. The lockfiles
match outside the AbsoluteJS archive entries. Each row compares six
pairs of fresh processes, alternating revision order within one mode.
Direct calls use the same 100,000 warm-up and 60,000 measured calls as
the previous isolation test. HTTP uses eight connections, a 1.5 second
warm-up and a shorter two-second measurement. Compare within this run.

Values are medians. Change is the median of paired percentage changes.
The bracketed sign interval spans all six changes. With independent
continuous pairs it covers the population median with probability
96.875%. Shared host contention may correlate measurements.

| Case | Mode | Metric | Before | After | Change [range] |
|---|---|---|---:|---:|---:|
| Direct | JIT | CPU µs/req | 3.72 | 3.42 | -8.7% [-18.9, -3.8] |
| Direct | JIT | µs/call | 3.47 | 3.18 | -8.3% [-18.6, -3.6] |
| Direct | AOT | CPU µs/req | 6.25 | 4.79 | -23.3% [-30.3, -18.5] |
| Direct | AOT | µs/call | 6.27 | 4.79 | -23.3% [-31.7, -18.5] |
| Plugin off | JIT | CPU µs/req | 1.84 | 1.93 | +4.4% [-3.4, +6.2] |
| Plugin off | JIT | µs/call | 1.55 | 1.62 | +3.3% [-7.8, +7.6] |
| Plugin off | AOT | CPU µs/req | 1.46 | 1.45 | -1.3% [-6.4, +2.8] |
| Plugin off | AOT | µs/call | 1.46 | 1.45 | -1.3% [-6.4, +2.8] |
| Minimal HTTP | JIT | req/s | 17,502 | 18,036 | +3.4% [-5.6, +10.6] |
| Minimal HTTP | JIT | CPU µs/req | 29.63 | 27.72 | -3.7% [-9.6, +6.6] |
| Minimal HTTP | JIT | p95 µs | 676 | 650 | -3.9% [-7.3, +6.7] |
| Minimal HTTP | AOT | req/s | 15,431 | 17,135 | +9.3% [+4.0, +12.7] |
| Minimal HTTP | AOT | CPU µs/req | 37.76 | 32.67 | -10.9% [-17.6, -4.1] |
| Minimal HTTP | AOT | p95 µs | 811 | 728 | -8.3% [-13.0, -4.7] |
| CRM HTTP | JIT | req/s | 16,791 | 17,435 | +2.6% [-2.3, +7.2] |
| CRM HTTP | JIT | CPU µs/req | 33.82 | 31.94 | -4.5% [-6.7, -2.4] |
| CRM HTTP | JIT | p95 µs | 725 | 690 | -3.1% [-8.8, +2.0] |
| CRM HTTP | JIT | Peak RSS MiB | 264.56 | 267.20 | +0.4% [-7.0, +3.3] |
| CRM HTTP | JIT | Final anon MiB | 124.54 | 123.88 | -0.9% [-4.3, +7.4] |
| CRM HTTP | AOT | req/s | 15,051 | 16,173 | +6.1% [-6.4, +12.4] |
| CRM HTTP | AOT | CPU µs/req | 37.83 | 35.26 | -8.7% [-18.0, +16.5] |
| CRM HTTP | AOT | p95 µs | 829 | 756 | -8.1% [-12.1, +4.3] |
| CRM HTTP | AOT | Peak RSS MiB | 108.06 | 106.91 | -1.2% [-1.6, -0.8] |
| CRM HTTP | AOT | Final anon MiB | 22.44 | 19.30 | -14.2% [-19.1, +5.8] |

All six direct pairs improved in both modes. The plugin-off control varied
in both directions. Minimal AOT HTTP throughput improved in every pair.
Across 1,597,265 measured HTTP responses, both CRM modes improved throughput
in five of six pairs. CRM AOT peak RSS fell by about 1 MiB consistently.
Final anonymous memory varied more widely. Peak RSS is the process high-water
mark. The final anonymous sample includes allocations still awaiting collection.

The new CRM AOT median of 16,173 requests/s still trails JIT at 17,435.
The modes were paired by revision, so this cross-mode comparison is descriptive.
Keep JIT as the default pending dedicated-host API and SSR validation.
The remaining gap has no confirmed compiler cause.

All 12 missing-route comparisons across the two apps, two modes and
three request header variants matched status, content type and body.
Neither fixture has a custom 404 page. Both returned the same 72-byte
problem JSON with status 404. The framework integration tests cover
the custom HTML and HTMX pages separately.

## Linux CSRF protocol lookup and CRM dispatch

[Candidate 8666f685](https://github.com/absolutejs/absolutejs/commit/8666f685fddd29f9d45cc4c175d8650d1d4a50f0)
defers `isHttpsRequest` until the form hook actually has a new CSRF
cookie to serialize. The [404 hook baseline](https://github.com/absolutejs/absolutejs/commit/e85f4c56c5a5c50267b9cbc67cd27364aaa57350)
parsed the URL and checked forwarding headers on ordinary HTTP JSON
responses. A regression test counted one URL read before and zero after.
The same HTTPS and proxy rules still decide the Secure flag. The checks
for embedded tokens and private cache headers remain independent of
cookie issuance. All 29 focused unit tests and 10 integration tests
passed, including browser submissions through a proxy.

[Raw data](results/crm-protocol.json) and
[reproduction steps](README.md#linux-csrf-protocol-lookup-and-crm-comparison).
Local WSL2 Linux x64, patched Bun 1.5.0+absolute.1 and the same pinned CRM
and Elysia versions as above. Both builds reported on-demand root rendering.
Six rounds reverse process order on alternate rounds and rotate the cases.
Each process runs only one workload. The CRM client uses eight persistent
loopback connections, a 1.5 second warm-up, three seconds of measured API
traffic or five seconds of measured mixed React, Vue, Svelte and Angular
SSR traffic. The direct diagnostic warms up with 100,000 calls and measures
60,000, validating each JSON response. It includes request construction
and response consumption.

Values show medians and the median paired percent change. Brackets give
the full range of six paired changes. This is a 96.875% sign interval
under independent continuous sampling. Host activity may correlate runs.
CPU is process CPU per request. Memory is the process RSS high-water mark.

### Revision comparison

| Case | Mode | Metric | Before | After | Change [range] |
|---|---|---|---:|---:|---:|
| Direct | JIT | µs/call | 3.44 | 3.66 | +3.7% [-32.5, +18.0] |
| Direct | AOT | µs/call | 5.98 | 5.47 | -3.6% [-34.6, +47.5] |
| CRM API | JIT | req/s | 14,113 | 14,820 | +3.9% [-16.5, +27.5] |
| CRM API | JIT | CPU µs | 41.70 | 39.36 | -3.5% [-28.6, +25.4] |
| CRM API | JIT | p95 µs | 880 | 806 | -4.2% [-30.2, +15.2] |
| CRM API | JIT | Peak MiB | 269.90 | 264.53 | +0.2% [-4.7, +2.3] |
| CRM API | AOT | req/s | 13,409 | 14,614 | +1.8% [-29.8, +22.3] |
| CRM API | AOT | CPU µs | 44.62 | 40.10 | -0.3% [-27.1, +61.2] |
| CRM API | AOT | p95 µs | 896 | 825 | -0.8% [-18.0, +55.1] |
| CRM API | AOT | Peak MiB | 106.61 | 106.88 | +0.5% [-0.7, +0.9] |
| Plugin off | JIT | µs/call | 2.30 | 2.25 | +0.5% [-9.1, +22.6] |
| Plugin off | AOT | µs/call | 2.16 | 1.86 | -3.8% [-33.0, +31.5] |
| CRM SSR | JIT | req/s | 1,044 | 1,006 | +4.5% [-26.7, +5.9] |
| CRM SSR | JIT | CPU µs | 1244.59 | 1298.10 | -1.9% [-7.3, +34.3] |
| CRM SSR | JIT | p95 µs | 16,638 | 16,974 | -4.2% [-9.5, +32.6] |
| CRM SSR | JIT | Peak MiB | 380.67 | 370.26 | -0.5% [-3.1, +0.6] |
| CRM SSR | AOT | req/s | 1,217 | 1,161 | +1.7% [-13.4, +31.9] |
| CRM SSR | AOT | CPU µs | 834.04 | 875.52 | -2.0% [-24.1, +16.1] |
| CRM SSR | AOT | p95 µs | 13,870 | 14,247 | +3.5% [-20.1, +11.6] |
| CRM SSR | AOT | Peak MiB | 117.69 | 117.87 | +0.5% [-1.6, +1.5] |

### Remaining mode difference

| Case | Metric | JIT | AOT | Change [range] |
|---|---|---:|---:|---:|
| Direct | µs/call | 3.66 | 5.47 | +44.5% [+15.6, +151.5] |
| CRM API | req/s | 14,820 | 14,614 | +3.0% [-32.3, +14.3] |
| CRM API | CPU µs | 39.36 | 40.10 | -6.1% [-20.2, +78.2] |
| CRM API | p95 µs | 806 | 825 | -0.8% [-12.1, +59.5] |
| CRM API | Peak MiB | 264.53 | 106.88 | -59.7% [-62.6, -58.5] |
| Plugin off | µs/call | 2.25 | 1.86 | -14.5% [-37.3, +3.8] |
| CRM SSR | req/s | 1,006 | 1,161 | +40.1% [-30.8, +64.0] |
| CRM SSR | CPU µs | 1298.10 | 875.52 | -44.5% [-51.1, +15.8] |
| CRM SSR | p95 µs | 16,974 | 14,247 | -25.4% [-38.6, +44.5] |
| CRM SSR | Peak MiB | 370.26 | 117.87 | -68.3% [-69.5, -67.3] |
| Omit request-context | µs/call | 3.62 | 5.14 | +32.7% [+21.7, +88.9] |
| Omit form-action-runtime | µs/call | 3.02 | 6.50 | +82.6% [+59.4, +160.6] |
| Omit asset-cache | µs/call | 3.93 | 5.99 | +52.0% [+43.1, +60.4] |
| Omit cache-tags | µs/call | 3.78 | 6.78 | +54.8% [+35.5, +91.8] |

Across 1,157,101 measured HTTP responses, every throughput comparison
between revisions included reversals. The plugin-off AOT control varied
from −33% to +31% between revisions despite bypassing the changed hook.
The change eliminates redundant work but this run cannot establish a
throughput or memory benefit from that change. Paired percentages can
even differ in sign from changes between the two marginal medians.

AOT took longer on the full direct-call path in all six candidate pairs.
Omitting request context, form actions, asset caching or cache tags
individually left that pattern intact. With the entire plugin off the
range included parity. These probes change the generated handler as
well as the work it performs. They cannot assign the difference to one
hook or prove a compiler bug. A useful next control would preserve the
generated hook count and async shape while substituting trivial bodies
in a diagnostic fixture.

The strongest difference between modes was peak RSS. Every candidate
pair favored AOT for API and SSR memory. Throughput varied in both
directions for both workloads. Repeat on a dedicated machine before
changing defaults. This local run does not meet that gate.

## Elysia rc.13 matched dispatch

[AbsoluteJS c71b1f74](https://github.com/absolutejs/absolutejs/commit/c71b1f74abce88a3d38254a6535370bd3c9ca2da)
updates development, overrides, migration fallback and packed template
checks to Elysia 2.0.0-rc.13. The pinned fixture resolved a single
Elysia installation and memoirist 1.2.5. The package peer range remains
unchanged. All 187 focused framework checks passed. All 18 CRM browser
workflows passed on JIT, standalone AOT and shared AOT. The CRM root
rendered on demand. The diagnostic AOT build emitted compiler warnings
including unresolved dynamic require targets and runtime regular
expressions. The browser checks do not cover every optional dependency.

[Raw data](results/dispatch-shape.json) and
[reproduction steps](README.md#elysia-rc13-matched-dispatch).
Eight rounds on Linux x64 WSL2 with Bun 1.5.0+absolute.1 alternate mode
order and reverse factory order every two rounds. Each process warms up
for 100,000 calls then measures 60,000. All 128 processes use the same
contacts handler, create a Request and validate the JSON response on
every call. One binary per mode serves all cases. The Elysia-generated
route text and parameter list are compared at runtime before binding.
The embedded case compiles that same factory as program source.
The runtime-generated case invokes the factory Elysia normally creates
through `new Function`.

All cases preserve two request callbacks, one before-handle callback,
one after-handle callback and three response mappers. All seven are
synchronous around the async route. In `full` all are real. In `empty`
all return undefined. In `request` only the two request callbacks are
real. In `route` only the five route callbacks are real. The last two
are diagnostic controls. Request context set by one stage can affect
work in later stages, so their costs are not additive.

Times are median elapsed microseconds per call. Changes are medians
of paired percentage changes, with the full eight-pair range in brackets
(the sign interval with at least 95% coverage assuming independent
continuous pairs). Shared host activity can correlate observations.
The first table compares modes and the second compares factories.

| Real hook bodies | Factory | JIT | AOT | Paired change [sign interval] |
|---|---|---:|---:|---:|
| full | dynamic | 3.08 | 4.67 | +56.2% [+30.8, +110.8] |
| full | embedded | 3.04 | 3.27 | +14.2% [-12.8, +37.2] |
| empty | dynamic | 2.03 | 3.26 | +61.4% [+49.5, +104.6] |
| empty | embedded | 1.84 | 2.08 | +11.9% [-6.9, +18.3] |
| request | dynamic | 2.29 | 3.42 | +59.2% [+42.1, +71.2] |
| request | embedded | 2.28 | 2.44 | +11.8% [-16.8, +21.4] |
| route | dynamic | 2.69 | 4.09 | +54.6% [+36.9, +100.5] |
| route | embedded | 2.44 | 2.63 | +17.4% [+4.1, +50.8] |

| Real hook bodies | Mode | Dynamic | Embedded | Paired change [sign interval] |
|---|---|---:|---:|---:|
| full | jit | 3.08 | 3.04 | +1.1% [-17.0, +9.0] |
| full | aot | 4.67 | 3.27 | -31.7% [-41.0, -17.6] |
| empty | jit | 2.03 | 1.84 | -5.1% [-15.7, +20.2] |
| empty | aot | 3.26 | 2.08 | -34.1% [-43.4, -32.1] |
| request | jit | 2.29 | 2.28 | +1.5% [-6.4, +11.6] |
| request | aot | 3.42 | 2.44 | -28.6% [-34.6, -26.7] |
| route | jit | 2.69 | 2.44 | -7.9% [-13.6, +1.2] |
| route | aot | 4.09 | 2.63 | -27.6% [-51.6, -13.6] |

The dynamic factory showed a consistent AOT penalty even when every
hook body was empty. Embedding the identical handler reduced elapsed
time in every AOT pair across all four settings. With all real callbacks,
the paired median reduction was 31.7%. JIT changed in both directions.
This points to how the generated route executes under Bun AOT as a
substantial contributor. It does not establish a Bun correctness bug,
prove parity with JIT, or predict an HTTP throughput improvement.

The comparison holds Elysia fixed at rc.13. It cannot measure the
upgrade from rc.1. No production code uses these diagnostic substitutions.
The next test is Elysia's shipped `elysia/plugin/aot/bun` with an explicit
entry, verifying build-time capture, runtime route matching, fallback on
drift, and real CRM HTTP and SSR traffic before changing defaults.

## Elysia route capture on Linux CRM

[Compiler 0372f51f](https://github.com/absolutejs/absolutejs/commit/0372f51fc5e7341842529b0e368dbf5d47989072)
adds opt-in `compile.elysiaAot` to the paired AOT build. The baseline
uses [c71b1f74](https://github.com/absolutejs/absolutejs/commit/c71b1f74abce88a3d38254a6535370bd3c9ca2da)
for ordinary AOT and JIT. The two verified packages use Elysia
2.0.0-rc.13 and the same dependency lock outside AbsoluteJS. Both use
patched Linux x64 Bun 1.5.0+absolute.1 on this WSL2 machine.

[Raw measurements](results/route-pairs.json) and
[reproduction steps](README.md#elysia-route-capture-on-crm-http-and-ssr).
A disposable prebundle probe verified Elysia reconstructed the API and
all four SSR handlers. A separate test changed the hook list and checked
that Elysia warned and served the updated response. The deployed code
retains the runtime compiler. The actual load test used untouched
standalone binaries, separate server and client CPU sets, eight persistent
connections and one workload per process. The API ran for three measured
seconds and mixed React, Vue, Svelte and Angular SSR for five, each after
1.5 seconds of warm-up. The client checked every measured response. The
harness rejects Elysia fallback warnings during the timed runs.

The CRM root rendered on demand. The JIT build with the option present
contained no registration module. All 18 browser workflows passed with
the candidate across JIT, standalone AOT and shared AOT. Shared AOT was
checked for functionality only.
The timed servers completed 905,545 requests. Each of the six rounds used
a different permutation of the three builds. Each build ran first,
second and last twice per workload. Values are medians. Changes are
median paired percentage changes with the full range of six changes
in brackets. That range gives a 96.875% sign interval under independent
continuous sampling. Contention on this shared host can correlate runs.

| Workload | Metric | JIT | AOT | With capture | vs AOT | vs JIT |
|---|---|---:|---:|---:|---:|---:|
| API | req/s | 15,881.6 | 14,129.5 | 13,859.3 | +7.8% [-48.2, +18.1] | -7.3% [-50.8, -0.1] |
| API | CPU µs/req | 35.9 | 44.7 | 41.1 | -12.2% [-17.4, +116.6] | +8.7% [+0.6, +173.8] |
| API | p95 µs | 768.5 | 864.0 | 875.0 | -8.7% [-15.0, +145.8] | +13.1% [+2.7, +143.7] |
| API | Peak RSS MiB | 282.1 | 109.2 | 107.3 | -1.7% [-3.3, -0.9] | -62.2% [-63.3, -60.6] |
| SSR | req/s | 1,303.4 | 1,412.5 | 1,573.5 | +11.4% [-26.5, +47.1] | +19.3% [-2.5, +75.0] |
| SSR | CPU µs/req | 1,027.3 | 749.1 | 671.0 | -10.0% [-31.8, +36.4] | -33.6% [-56.8, -18.5] |
| SSR | p95 µs | 13,142.5 | 11,783.5 | 10,299.5 | -12.8% [-32.4, +38.5] | -19.5% [-42.4, -1.9] |
| SSR | Peak RSS MiB | 386.6 | 123.5 | 121.8 | -1.4% [-2.3, -0.9] | -68.4% [-69.0, -68.2] |

The standalone grew from 232.44 to 233.97 MiB.
The shared program grew from 80.83 to 82.36 MiB.

Capture improved throughput in four of six pairs for each workload
against ordinary AOT. The changes varied enough to include substantial
regressions. For the API the median of paired changes is positive even
though the median of all captured rates is lower. This is possible
because the two summaries pair observations differently. The earlier
31.7% direct dispatch reduction does not establish a site speedup.

Peak RSS fell slightly in all six pairs for both workloads against
ordinary AOT. Most of the savings versus JIT were already present with
ordinary AOT. Captured AOT served fewer API requests per second than
JIT in every round, while SSR process CPU per request and p95 latency
were lower in every round. Keep capture opt-in and repeat the comparison
on a dedicated machine before making a default decision.

## Elysia AOT framework and native compatibility

[Compatibility results](results/route-matrix.json) and
[reproduction steps](README.md#elysia-aot-framework-and-native-compatibility).
On Linux x64 under WSL2, the [signed compiler revision](https://github.com/absolutejs/absolutejs/commit/0372f51fc5e7341842529b0e368dbf5d47989072)
passed with patched Bun 1.5.0+absolute.1 and Elysia 2.0.0-rc.13.
The CLI's six active framework keys are covered. Ember remains paused.
The package signature verified and all 1,588 installed distribution
files matched the tarball with no extras. This report is supplemental
test evidence. The package signature covers the npm archive only.

| Fixture | Standalone AOT | Shared AOT | Checks |
|---|---|---|---|
| React, Vue, Svelte, Angular individually | Pass | Pass | Captured registration, dynamic page marker, API JSON and referenced JavaScript assets |
| HTML and HTMX | Pass | Pass | UTF-8 page and fragment, runtime label and route parameter, 404, changed hook list and expected fallback warning |
| Mixed site | Pass | Pass | Four interactive SSR pages, three islands on one React host, state retention, streaming, WebSocket echo, native addon and WASM |
| Packed application | Pass | Pass | Compute thread and process workers, linked shared library, task recovery, runtime file, environment and tamper rejection |

The isolated framework and markup tests ran offline with no checkout or
application packages mounted. The shared variant also mounted the pinned
runtime. The mixed site ran in containers with a loopback port for
Chromium. Its JIT control passed the same checks, including 404s for
private package files. The dynamic fixtures reported zero prerendered
pages as intended. The normal runs showed no unexpected Elysia fallback
warnings in the collected logs.

The packed test installed without optional dependencies, tested prebuilt
startup and then removed its application tree before launching the copied
outputs. It passed 64 assertions across the prebuilt server and the AOT
pair. It tested extraction and rejection of a modified native library on
the host. Its optional WebView probe was disabled. Browser interaction
coverage comes from the mixed-site Chromium checks.

This matrix checks functionality on one operating system. It does not
measure throughput, prove production readiness or cover the remaining
deployment and diagnostics checks.

## CRM tree shaking and runtime trimming

On 2026-12-30 we tested Linux x64 under WSL2 on CPUs 0, 2, 4 and 6.
Builds ran sequentially with 3 GiB memory high, a 4 GiB limit and a
1 GiB swap limit. We verified the signed [AbsoluteJS package source](https://github.com/absolutejs/absolutejs/commit/0372f51fc5e7341842529b0e368dbf5d47989072)
and archive, used Elysia 2.0.0-rc.13 with registration capture enabled,
and reused one dependency template. The [reproduction steps](README.md#crm-tree-shaking-and-runtime-trimming)
pin the inputs. Sizes are single-build observations. Browser checks and
local manifests are unsigned.

### Compiler capability

Bun 1.5.0 and the candidate both report upstream revision 9749a871a.
On a program that only prints 42, ordinary AOT produced 70,385,040 bytes
with stock Bun and 159,598,960 with the candidate. Stock with explicit
trim produced 19,390,800 bytes. The candidate returned `NoTrimTable`
for both JIT and AOT trim requests. A trim explanation alone can succeed
even when trimming fails.

The [candidate build script](https://github.com/absolutejs/patched-bun/blob/6786c1a74af0e01193135f1a39e3aff2f7176c9f/scripts/build.sh)
omits `--trimmable=on`. Bun [defaults that setting off](https://github.com/oven-sh/bun/blob/9749a871ac9f4fec0bc51eea60116890314e5e37/scripts/build/config.ts#L1520-L1526).
Its [compiler](https://github.com/oven-sh/bun/blob/9749a871ac9f4fec0bc51eea60116890314e5e37/src/cli/compile_command/trimming.rs#L57-L84)
can drop tools even without explicit trim and silently copies the whole
runtime when the table is missing. Rebuild with the flag and invalidate
the script's version-only resume marker before repeating the checks.
This requires a release build configuration change. No extra source patch
has been established.

### CRM sizes

| Compiler and options | Server JS, bytes | Standalone, bytes | Shared program, bytes |
|---|---:|---:|---:|
| Patched, tree shaking disabled in server and final builds | 56,669,585 | 287,820,144 | 128,845,933 |
| Patched, defaults | 21,076,348 | 245,336,432 | 86,363,696 |
| Stock, defaults | 21,076,348 | 226,700,752 | 86,363,696 |
| Stock, explicit standalone trim | 21,076,348 | 222,081,296 | 86,363,696 |

Tree shaking already saves about 40.5 MiB in both formats. The two stock
builds and the patched default had byte-identical server JS. The stock
default standalone was 17.8 MiB smaller than the patched default. A
matched patched rebuild is needed to isolate the cause of that difference.
On stock, explicit trim saved another 4.4 MiB (2.0%). The shared program
excludes the runtime and was compiled without explicit trimming throughout.

The [sanitized report](results/crm-size.json) counts compiler messages.
Bun identified 92 dynamic import, 41 runtime code, 31 eval and 5 native
code blockers. These are static analysis findings. They do not establish
that every call happens in production. The compiler kept JIT and AOT
code generation and all locales. It reported removing 24 features including
`node:http2`, `node:vm`, `Intl.Segmenter` and `Intl.DisplayNames`. A
late call from a plugin or dynamic module could still fail.

All 24 CRM Chromium lead workflows passed across React, Vue, Svelte,
Angular, HTML and HTMX on both formats for both stock runs. Only the
standalone in the trim run had explicit trim enabled. This exercise
did not cover the packed native suite, arbitrary plugins, rare APIs,
Windows or a rebuilt patched runtime. Keep explicit trim experimental
and disabled by default. No throughput or peak memory claim is implied.

## Matched Linux patched runtime rebuild

On 2026-12-30 we ran the [patched comparison](README.md#matched-linux-patched-runtime-rebuild)
with the same signed CLI and Elysia rc.13 setup as above. Both Bun builds
have the same patched source tree and revision. The rebuild enables
`--trimmable=on` at link time. Its [signed archive record](https://github.com/absolutejs/patched-bun/blob/ed0ba946e6fca391fc41b263c0034b834ceaa5c7/evidence/1.5.0%2Babsolute.1/linux-x64-trimmable.txt)
binds the new compiler to the recipe. The [local measurements](results/crm-trimmable.json)
include both compiler hashes. The server JS matched byte for byte across
the three builds in this run. Compare within this run because the build
path differs from the earlier stock comparison.

| Linux x64 AOT | Standalone bytes | Shared program bytes |
|---|---:|---:|
| Original patched candidate | 245,336,432 | 86,363,731 |
| Rebuilt candidate, default AOT | 226,716,856 | 86,363,731 |
| Rebuilt candidate, explicit standalone trim | 222,093,176 | 86,363,731 |

The default AOT standalone saved 17.8 MiB (7.6%). Explicit API trimming
saved another 4.4 MiB (2.0% of the rebuilt default). The shared programs
all used matching external runtimes and had no explicit trim setting.
All 36 Chromium workflows passed across three pairs and the six CRM
frontends. The trim report still lists 169 blockers and 24 removals.
Keep explicit trimming off pending native, plugin and infrequent API
coverage. These size comparisons do not measure speed or memory use.

## Native workers and plugin compatibility

On 2026-12-30 we tested the Linux x64 trimmable candidate
`3e2f1778` using the signed CLI at `0372f51f`, Elysia 2.0.0-rc.13 and
a 4 GiB memory cap. [Reproduction](README.md#native-workers-and-plugin-compatibility-under-trim)
and [observations](results/trim-compat.json) cover two independent failures.

**Process workers block the default standalone AOT rollout.** After
removing the app tree, both default and explicitly trimmed AOT standalones
returned HTTP 500 on the native sum endpoint. The process worker restarts
the executable with `BUN_BE_BUN=1`. Its stderr confirmed the Bun command
line was removed. The [minimal relaunch test](trim-runner.sh) reproduces
the failure without AbsoluteJS. The earlier non-trimmable Linux build
masked it. The shared programs passed before both standalone failures.
JIT passed 42 assertions. Keeping `run` and `interpreter` via the trim
allow list passed 65 assertions including native calls, worker recovery
and modified-library rejection. The extra assertion checks trim activity.
The packed test skips optional WebView coverage.

**Plugin results depend on when the compiler sees the code.** A real
AbsoluteJS compile plugin injected an adapter. The bundled implementation
passed all five calls in both formats. Disk imports were denied by default
in both formats, even without explicit trimming. When explicitly enabled
for the trusted fixture, all five calls passed without trimming. Explicit
standalone trimming gave these results on both patched and stock Bun 1.5.0
(stock Linux x64 SHA-256 prefix `323303f7`).

| Late plugin call | Trimmed result |
|---|---|
| VM context and HTTP/2 settings | ERR_MODULE_NOT_FOUND |
| Segmenter and display names | ERR_FEATURE_REMOVED |
| Format 42 meters | Process exits 70, missing ICU units.res |

Keeping `node-vm`, `http2`, `intl` and `intl-segmenter` restored all five
on both runtimes. The shared programs passed. These allow lists cover
specific fixtures. They cannot establish safety for arbitrary worker or
plugin code. Leave disk loading and explicit trim disabled by default.
The signed artifacts authenticate the runtime and compiler package. These
local compatibility results are unsigned.

## Standalone process worker fix

On 2026-12-30 we tested [the bundled process entry](https://github.com/absolutejs/absolutejs/commit/c17bfed5eaef49070814bb38a4a1a9d07a81aba8)
on Linux x64 using trimmable Bun 1.5.0+absolute.1 (`3e2f1778`) and
Elysia 2.0.0-rc.13. The signed package SHA-256 was
`70e1fa409baa420fa640aed5122ce730d08458cd4c7beae26c8a6cebd2286847`.
[Reproduction steps](README.md#bundled-compute-process-workers) pin the
CRM source and package. This run used a 4 GiB limit, serial builds and
two build workers.

The packed test passed 68 assertions across prebuilt, shared and standalone
AOT and 44 in the JIT run. The process task ran in a separate PID and
returned the expected native square, segment count and unit formatting.
The fixture also checked Rust tasks, thread recovery and rejection of a
modified native library. Standalone worker startup without IPC failed
as expected. The WebView option was disabled.

CRM passed all 18 Chromium workflows across JIT and the AOT pair.
Standalone AOT measured 226,716,856 bytes, exactly matching the previous
trimmable default and retaining the 17.8 MiB saving. The shared program
measured 86,363,748 bytes, 17 bytes larger than the earlier observation.
These are local size measurements from separate runs. The package
signature authenticates the npm archive only.

The diagnostic standalone trim run passed 69 packed assertions, including
confirmation that Bun reported 21 removals. It used no worker allow list.
This result covers the bundled worker fixture. The late disk plugin issue
remains open and explicit trimming stays disabled by default. Windows and
other targets were outside this Linux run.

## ICU unit formatting in a late module

The [two-file reproduction](trim-icu.sh) for [Bun #51921](https://github.com/oven-sh/bun/issues/51921)
ran on 2026-12-30 with Linux x64 under WSL2. Stock Bun 1.5.0
(`323303f7`) and the trimmable patched build (`3e2f1778`) gave the same
results. Each host permits loading a trusted local module from disk.
Neither build uses locale filtering.

| Host build | Plugin outcome | Exit |
|---|---|---:|
| AOT with PluralRules, default settings for trimming | 42 m | 0 |
| Trimmed AOT without PluralRules | Caught ERR_FEATURE_REMOVED | 0 |
| Trimmed AOT with PluralRules and intl retained | 42 m | 0 |
| Trimmed AOT with PluralRules | Missing icudt79l/units.res, diagnostic 12 | 70 |

Bun attributes retention of number formatting to PluralRules while
removing unit support. The late module reaches ICU and the process exits
before its catch block runs. Stock also exited 70 without the explanation
flag. The test uses no framework code. This result concerns a disk-enabled
host with explicit trimming. Ordinary AbsoluteJS builds leave both off.

## Compiled production diagnostics and shutdown, 2026-12-30

Linux x64, Elysia 2.0.0-rc.13. The signed local framework package at
[c91096a8](https://github.com/absolutejs/absolutejs/commit/c91096a8e5c5076974b3251e3cb76b598b8454f8)
was rebuilt twice with Bun 1.4.2. Both archives matched SHA-256
`7a4af891cf3715dd8c5cffc6afd5f8f1158c237aaa8fe99391c3242739df21a0`.
The compiler and shared runtime were the Linux trimmable candidate
1.5.0+absolute.1, SHA-256
`3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436`.
The signed receipt binds the framework package. The following runtime
checks are separate local observations.

[All 12 child processes](results/compiled-diagnostics.json) passed. Each
format returned a generic HTTP 500, logged the project location
`fault.ts:3:13`, served the public stylesheet, rejected four non-public
paths with 404 and handled the next request. AOT adds the first mapped
project location to the framework's error log when both maps exist.
Application stack strings retain Bun's generated locations.

| Scenario in JIT, standalone AOT and shared AOT | In-flight response | Stop hooks | Exit |
| --- | --- | --- | --- |
| SIGTERM with readiness returning 503 during grace | 200 | 1 | 143 |
| SIGINT without readiness grace | 200 | 1 | 130 |
| SIGTERM beyond the drain deadline | closed | 1 | 143 |
| Second SIGTERM during grace | closed | 0 | 143 |

The last case explicitly requests immediate exit. These results cover
an initialized HTTP listener with runtime fallback on Linux.

The native fixture passed 68 assertions with shared and standalone AOT,
and 44 in JIT. The pinned CRM example at `be13ab95` passed all 18 browser
workflows across React, Vue, Svelte, Angular, HTML and HTMX. Each server
logged a completed drain after the browser run.

## Linux relocation and runtime configuration

2026-12-30, Linux x64, Elysia 2.0.0-rc.13.
[Framework change](https://github.com/absolutejs/absolutejs/commit/4e7ab94187d453daf3d3ce6a97f1f4a479dd6cda)
built twice with Bun 1.4.2. The identical signed package has SHA-256
`49c993a87b5ef2d7029cec2b1f44d8316d06d4f8042eeab736aa59bac0767091`.
The compiler and shared runtime were patched Bun 1.5.0+absolute.1
`3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436`.
The runtime observations are separate from the framework package receipt.

| Fixture output | Default bytes | Disk loading enabled, bytes | Difference |
| --- | ---: | ---: | ---: |
| Standalone AOT | 180,169,912 | 180,210,872 | +40,960 |
| Shared program | 39,814,218 | 39,855,222 | +41,004 |

These are single builds of a small fixture with distinct output names.
The JIT binary was 167,414,200 bytes. The shared program needs a matching
runtime. External settings and plugin files are excluded from these sizes.

[All 40 launches](results/relocation.json) passed. Each format ran eight
cases with the original app directory moved away. The two shared variants
used the verified CLI launcher and a local manifest digest recorded at
build time. The bare launch needed no settings or disk modules.

* A literal lazy import worked in all five variants. Environment overrides
  won over the external JSON file. Relative paths resolved from
  `ABSOLUTE_LAUNCH_DIR` even after the working directory changed.
* Both default AOT programs rejected a present external plugin. JIT and
  both explicitly enabled AOT programs loaded the plugin and its sibling
  dependency. Missing files produced a distinct missing-module diagnostic.
  Plugin errors were confined to the affected requests.
* Missing settings, invalid JSON and invalid application settings produced
  one initialization diagnostic and generic uncached 503 responses on
  runtime routes, including readiness. Embedded CSS stayed available.
  Healthy servers still returned 404 for unknown routes.
* SIGTERM before the first HTTP request drained and exited 143 without
  loading the app. Concurrent initial requests evaluated the app once.

A diagnostic assertion in the first pass conflated absent files with
blocked files. The full rerun checked those cases separately against
the same artifacts. No compiler or framework change was needed for that
distinction.

## Linux compiled observability

2026-12-30, Linux x64, Elysia 2.0.0-rc.13. Two independent builds of
[5ee34a9e](https://github.com/absolutejs/absolutejs/commit/5ee34a9e61c97ecb97b0d1249ad19e3e0577cc6f)
with Bun 1.4.2 produced identical framework archives. Verified signed
package SHA-256
`58e64a042bd6c24dc92a49c7bb87eb9afc452482a6e58eb6a73e01dc92356dfc`.
Compiler and shared runtime were the Linux x64 1.5.0+absolute.1 candidate
`3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436`.
The observations below are supplemental to the package receipt.

On the prior signed package at `4e7ab941`, the client received a 409
Response and a 500 error page but the JSON access records showed 200
for both. One failed React shell produced both a stream and a page
report. Its page span ended with neither an exception nor an error
status. This reproduced across all three formats with the initial
fixture. The expanded fixture adds early and late Suspense failures
and an explicit 503 override.

The intermediate package fixed those three issues. It also revealed that
the compiled fallback still logged an exception handled by the app.
The final [launcher revision](https://github.com/absolutejs/absolutejs/commit/a7ebe6d8db4d77898900827e2602c343a752d202)
exposes the live app to the fallback before dispatch. Two local builds
matched and the signed package verified with SHA-256
`344f2dd4e7c039eb0e99a92e7442dff4fe1bdb4710c64930933e7a76b1f33e53`.

[Final observations](results/observability.json) for JIT, standalone
AOT and verified shared AOT, per process:

* All 13 batched JSON access records matched client status, severity,
  request ID, method and path. This includes the final slow response
  during SIGTERM. Two readiness probes and one embedded stylesheet were
  outside the app access log.
* A request accepting HTML received the custom 422 exactly once, without
  a fallback exception log. Both failed React shells returned the
  configured HTML error page with status 500.
* Six page spans and six response spans ended in the correct async
  context. The two failed shell spans each recorded one exception and
  an error status. The two successful shells with boundary failures
  each emitted one stream report. The two failed shells each emitted
  one page report. All four reports carried the expected request ID.
* The process started once, finished the active request, ran cleanup
  without a request ID and exited 143. The separate default-handler
  diagnostics and shutdown fixture passed all 12 cases again.

This tests a local tracer implementing the span interface. Exporter
delivery, sampling and collector backpressure remain unmeasured.

## Linux native dependency audit

2026-12-30, WSL2 Linux x64, Elysia 2.0.0-rc.13. The pinned
[framework](https://github.com/absolutejs/absolutejs/commit/a7ebe6d8db4d77898900827e2602c343a752d202)
package SHA-256 is `344f2dd4e7c039eb0e99a92e7442dff4fe1bdb4710c64930933e7a76b1f33e53`.
The local trimmable Bun 1.5.0+absolute.1 compiler and shared runtime use
`3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436`.
The signed framework receipt covers the package. The following measurements
come from separately compiled synthetic applications.

[Baseline inventory](results/native-audit.json) and
[explicit static configuration](results/native-audit-static.json).
[Reproduction](README.md#linux-native-dependency-audit).

| Baseline | Payload bytes | Runtime tree files | Runtime tree bytes |
| --- | ---: | ---: | ---: |
| JIT executable | 171,850,168 | 1,381 | 37,183,133 |
| Standalone AOT | 167,546,040 | 82 | 1,634,215 |
| Shared AOT program | 27,102,076 | 82 | 1,634,215 |

The shared program also needs the matching 159,222,320-byte runtime.
Each format materialized a separate 15,736-byte Node-API addon in TMPDIR.
The table counts logical file lengths inside the framework extraction
tree. It excludes the addon, optional asset archive and filesystem
overhead. The AOT tree was 95.6% smaller than JIT here. This measures
extracted disk bytes for one fixture, not resident memory or startup time.

### Load paths and deployment requirements

* **Server and assets.** JIT extracted an 11,290,342-byte server bundle
  and 1,298 dependency files totaling 24,258,559 bytes. AOT compiled
  server imports into the program and extracted neither. Both standalone
  formats ran without a checkout, installed packages, system Bun, Node,
  shell or compiler. Relative runtime data, two prerendered pages, two
  dynamic React pages and CSS all worked.
* **Native code.** The launcher embeds `compile.nativeAssets` as Bun file
  imports and assigns the runtime path to the configured variable. The
  synthetic addon loaded by that path returned 42. The Compute tree
  contained nine verified entries totaling 934,387 bytes. The C library
  used an ELF $ORIGIN search path for its sibling libmultiply.so.1.
  The two Rust libraries also needed the host libgcc_s.so.1. Without
  that library the three Rust calls returned 500 while the other eleven
  routes still worked. The executable and shared runtime both declared
  the glibc loader, libc, libpthread, libdl and libm. No libstdc++ was
  mounted. These requirements describe the tested binaries only.
* **Workers.** Thread execution, recovery after deliberate worker exit
  and a separate process performing C and ICU work passed. JIT uses
  the embedded Bun executable for the process worker. Standalone AOT
  re-enters its own executable with a bundled worker and IPC. Shared AOT
  uses the supplied runtime. See the [worker entry](https://github.com/absolutejs/absolutejs/blob/a7ebe6d8db4d77898900827e2602c343a752d202/src/cli/serverAot.ts).
* **Storage and verification.** The [launcher](https://github.com/absolutejs/absolutejs/blob/a7ebe6d8db4d77898900827e2602c343a752d202/src/cli/scripts/compile.ts)
  stages the runtime privately, rewrites manifest paths and verifies
  Compute before publishing a ready tree. Reuse verifies the Compute
  inventory again. Removing the C sibling caused exit 1 before listening.
  The original acceptance test also rejected a changed primary library.
  These checks cover Compute files. They do not authenticate every
  extracted dependency or the separate addon cache.
* **Read-only deployments.** Each cold launch with an empty read-only
  TMPDIR failed before listening. The same build and path worked after
  warming the cache and remounting it read-only. Provide a private,
  writable TMPDIR for first launch and upgrades. A read-only working
  directory disabled client asset retention with a warning. Pointing
  `ABSOLUTE_ASSET_ARCHIVE_DIR` at writable storage restored it. Use
  persistent storage for retention across releases.

### Runtime compilation fallback

The original acceptance fixture did not declare a supported `static`
setting. The launcher found two prerendered pages after capture.
A separate diagnostic build showed two request hooks during Elysia
capture and three at runtime, including the prerender lookup. Elysia
detected a changed route shape and compiled all nine API handlers and
both dynamic React routes at runtime. Their HTTP results still passed.
The fallback concerns Elysia route processing inside the AOT program.

Adding `static: { routes: 'all' }` to this fixture registered the hook
during capture. Both AOT outputs served the same pages with zero drift
warnings. The explicit case fails the audit if a warning returns.
The implicit case records warnings so an eventual compiler fix can
reduce the count. Investigate deterministic hook registration before
changing defaults. Preserve fallback when application hooks really change.

The matrix ran seven cases per output, including the explicit static pair,
for 35 launches. Ten expected startup rejections and 350 HTTP responses
matched their checks, including 15 expected Rust failures. The original
package acceptance tests also passed 44 JIT and 68 paired AOT assertions,
then another 68 on the static pair. This is filesystem isolation on one
Linux kernel. Windows, other ABIs, other addons and PAAS rollout remain open.

## Implicit prerender capture

2026-12-30, WSL2 Linux x64. The [framework fix](https://github.com/absolutejs/absolutejs/commit/bf9113736349ef38d3399abb9e0f4a4a35567b40)
uses the same Elysia 2.0.0-rc.13 and trimmable Bun 1.5.0+absolute.1 as
the [native audit](#linux-native-dependency-audit). Two local Bun 1.4.2
package builds matched. The verified package SHA-256 is
`0208f7492a41f2e57b15bed3749ae5cd7d2b24d6a2bcdeb319a3ecde6cb25e2e`.
The package receipt covers the framework archive. The launch observations
below come from separate local test apps.

The capture worker runs before compile generates pages. With no static
configuration, the empty build now reserves a synchronous request hook in
the same position as the page lookup. The launcher sets the same flag for
both AOT formats. When pages exist the real lookup runs. An empty build
avoids disk lookups and revalidation setup. Elysia still checks application
hook changes and can compile changed handlers at runtime.

| Implicit configuration | Original warnings per serving launch | Fixed | HTTP checks |
| --- | ---: | ---: | ---: |
| JIT | 0 | 0 | 70 |
| Standalone AOT | 11 | 0 | 70 |
| Shared AOT | 11 | 0 | 70 |

[Implicit results](results/prerender-capture.json) cover five serving
launches and two expected startup rejections per format. The original
two AOT formats logged 110 warnings across those serving launches. The
same routes now serve without warnings. This measures route fallback
and correctness. It does not quantify a startup time improvement.

The [explicit static control](results/prerender-capture-static.json)
also recorded zero warnings across both AOT outputs and 140 HTTP checks.
In total all 35 launches and 350 HTTP checks matched the original
expectations, including ten startup rejections and 15 deliberate Rust
failures. The package tests passed 44 JIT and 68 assertions per AOT pair.
The rerun also passed 149 focused unit tests and 25 server integration
tests covering guard enforcement and on-demand revalidation. The guard
and revalidation suites use production servers separately from the
isolated executable matrix. Windows remains untested here.

### Wider framework checks

The full Bun 1.4.4 unit run under a 1,800 MiB cap with one build worker
had 4,721 passes, four skips and four failures. Doctor, Compute relocation
and Vue worker invalidation passed individually with normal worker settings.
The API client test for an encoded slash failed in isolation on both the
parent and fixed sources under Bun 1.4.4 and patched 1.5.0. Reproduce with
`bun test ./tests/unit/client/apiClient.test.ts` in the framework checkout.
Keep this open before release. Typecheck and client bundle isolation passed.

See [captured page measurements](PAGE_COST.md) for first document, stylesheet, API, warm latency and RSS comparisons.
