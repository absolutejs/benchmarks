# First-request initialization in compiled CRM servers

See [private dependency map measurements](PRIVATE_MAPS.md) for fresh and reused JIT launches and stack trace compatibility.

**JIT spent most of its first request extracting the runtime.** In the eight-client mixed workload, the median first wave took 2,117 ms. Runtime setup took 1,543 ms, including 1,528 ms inside extraction. After restart with the extracted files available, the same wave took 587 ms. The median paired saving was 1,544 ms across six rounds. All six improved.

## Mixed first wave

Median milliseconds across six processes per cell. Each server is already listening. The last five columns break out server work. Bind and client overhead are omitted here. Medians are calculated independently.

| Format | Runtime directory | Client | Setup | Module load | Dependency evaluation | App setup | Dispatch |
|---|---|---:|---:|---:|---:|---:|---:|
| JIT | Fresh | 2,117.13 | 1,542.56 | 346.91 | 53.28 | 9.13 | 168.30 |
| JIT | Reused | 587.38 | 0.66 | 337.29 | 62.76 | 8.59 | 183.04 |
| Standalone AOT | Fresh | 81.99 | 36.56 | 13.92 | 9.58 | 1.44 | 19.23 |
| Standalone AOT | Reused | 51.32 | 0.29 | 13.33 | 12.95 | 1.39 | 19.80 |
| Direct shared AOT | Fresh | 118.25 | 52.74 | 17.66 | 11.49 | 1.77 | 23.56 |
| Direct shared AOT | Reused | 52.72 | 0.46 | 14.14 | 12.85 | 1.48 | 21.74 |

Fresh JIT spent 197.42 ms inside synchronous decompression. Most of the extraction interval falls outside those calls. It includes scheduling, reading embedded files, directory creation and writing files. The live policy took 1.24 ms within dispatch. Each mixed wave had one initializer and one policy computation across all eight requests. Keep the live guard check.

A single stored document shows the same pattern. JIT took 1,898 ms fresh and 425 ms on restart. Standalone AOT took 78 and 30 ms, direct shared AOT 87 and 31 ms. These are instrumented runs. Use the [unmodified baseline](FIRST_BURST.md) for headline comparisons.

## Why the formats differ

JIT materialized 28,789 files totaling 210,873,348 bytes, including 28,554 dependency files. Both AOT formats materialized 234 files totaling 19,694,029 bytes with no separate node_modules tree. This comparison describes the runtime directory only. The AOT program also contains bundled code.

A separate fresh JIT launch verified every dependency path and SHA-256 against the build output. The [file inventory](results/crm-init-files.json) includes 6,491 .map files totaling 64,662,821 bytes, about 38% of dependency bytes. The largest package by count was @hubspot/api-client with 5,347 files across all extensions. File count alone cannot establish which packages are safe to omit.

Next compare the existing output with a disposable JIT build that keeps dependency source maps in a private diagnostics archive. Check cold extraction, restart, package-relative assets, runtime stack traces and diagnostics before considering any default change. No files were excluded in these measurements.

## Measurement boundaries

This follows the [concurrent CRM comparison](FIRST_BURST.md) on WSL Linux x64 with Bun 1.5.0+absolute.1, Elysia 2.0.0-rc.13, examples be13ab95 and framework package dcb9ceba. The disposable CLI, framework and CRM copies emit monotonic nanosecond markers. The generated server retains its leading Bun pragma. The local diagnostic builds are unsigned. The package receipt applies to the framework input only.

Each of six rounds rotates or reverses format order and alternates workload order. Single requests alternate between stored HTML and HTMX across rounds. Mixed traffic releases eight clients together for HTML, HTMX, React, Vue, Svelte, Angular and two recent contacts requests. One fresh process extracts into an empty temporary directory. A second process uses the same binary and temporary directory with a fresh home, working directory and asset archive. Check the extraction markers appear once on the first launch and never on restart. This is an immediate restart with a warm filesystem cache. The comparison includes any other effects of temporary-directory reuse.

Client time starts at the first HTTP request over existing connections and ends after the last body read. It excludes process launch and listener startup. Server stages use their own clock. Setup begins at lazy initialization and ends at the module import call. Extraction covers the four file writers, including the time inside synchronous gunzip calls. Gunzip is nested within extraction and can overlap outstanding I/O. Subtraction does not measure pure disk time. Load ends at the first statement in the server bundle and includes loader work and any static imports. The dependency evaluation interval covers execution from that marker to the CRM module body. Application includes routes, prepare and plugins. Bind ends at the first call to the runtime handler. Dispatch runs through the last handler result, including guard inspection, route work and any rendering. Client residual includes transport and unmarked work. Separate medians need not add up.

[Raw measurements](results/crm-init.json) include phase markers, client times, peak RSS in KiB, synchronous inflate times in ns, and one inventory per format. Inventory values are file count and logical bytes under the published runtime directory. The app bucket covers files outside node_modules. Package groups use the first package name under node_modules, including its scope if present. Inventory is collected after both timed launches.

## Reproduce

Use the [first burst prerequisites](FIRST_BURST.md#reproduce) and the same two-CPU, 4 GiB user scope. From compiled-startup with the verified local runtime first on PATH, run

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/dcb9cebaa4ce10b13b623cb2500b37f8153d0112/*.tgz)
(cd "$work" && PROFILE_CRM_INIT=1 bash "$bench/first-burst.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B crm_init.py "$work" >"$work/init.json"
python3 -B crm_init_stats.py "$work/init.json"
taskset -c 4,6 python3 -B crm_init_files.py "$work" >"$work/files.json"
python3 -B -m unittest
```
