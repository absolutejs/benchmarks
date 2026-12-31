# Compiled startup on Linux

See [local glibc workload images](WORKLOAD_IMAGE.md) for Docker admission, read-only execution and PAAS edge rollback.

See [local PAAS edge cutover](PAAS_AOT.md) for signed test pins, replica loss and rollback across both Linux AOT formats.

See [isolated Linux AOT deployments](CLEAN_HOST.md) for host libraries, writable paths and concurrent verified launches.

See [post-import collection under sustained traffic](ASYNC_GC.md) for private-map JIT comparisons of automatic, async and sync modes.

See [minimal post-import GC measurements](IMPORT_GC.md) for fresh starts and restarts without heap profiling.

See [CRM heap and allocator measurements](RESTART_HEAP.md) for the effect of synchronous collection on restart peaks.

See [Linux restart memory](RESTART_RSS.md) for anonymous and file-backed RSS with private maps.

See [signed dependency map results](SIGNED_MAPS.md) for the production CLI comparison, including compilation costs.

See [private dependency map measurements](PRIVATE_MAPS.md) for fresh and reused JIT launches and stack trace compatibility.

See the [CRM initialization profile](CRM_INIT.md) for runtime extraction and module load timings.

See [CRM peak memory and concurrent first requests](FIRST_BURST.md) for a comparison across JIT and both AOT formats.

See [JIT route inspection and garbage collection](GUARD_GC.md) for the first-response cost of requesting collection.

See [JIT memory after warmup and idle](GUARD_MEMORY.md) for paired Linux memory snapshots.

See [live guard measurements](LIVE_GUARD.md) for the cost of route inspection and fallback.

See [captured page measurements](PAGE_COST.md) and the [typed application graph proposal](APPLICATION_GRAPH.md).

Measure a complete dynamic response separately from the time the socket accepts connections. The two workloads are the four-framework mixed-island page and the CRM example's in-memory recent contacts endpoint. They run locally with no production credentials. See [the first results](RESULTS.md).

## Reproduce the local run

Use Bash, Python 3.11+, Linux x64 glibc, curl, Docker with the node:22-bookworm image, Playwright Chromium and Node 26. Put the trusted local Bun 1.5.0+absolute.1 candidate on PATH. Use a verified local package from AbsoluteJS commit 393efd1d and an examples checkout containing 4353fe87. The framework repository's package receipt authenticates the package. The scripts do not download a candidate runtime or sign benchmark binaries.

```bash
cd compiled-startup
python3 -B -m unittest
work=$(mktemp -d)
archive="$HOME/abs/absolutejs/.git/local-receipts/393efd1d1d281cab775a6faa883d5027cba0b884/absolutejs-absolute-0.20.0-beta.631.tgz"
taskset -c 0,2 bash build.sh "$work/build" ~/abs/absolutejs ~/abs/examples "$archive" ~/.bvm/versions/1.4.4/bun
taskset -c 0,2 bash measure.sh "$work/build"
python3 -B report.py results/{mixed,crm,mixed-dirs,crm-dirs}.json
```

Use available CPU IDs on your machine. Allow several GiB of scratch space. The build downloads dependencies, checks the mixed fixture in fresh containers and builds JIT copies for diagnostics. CRM uses the example source unchanged with the candidate package and Elysia 2.0.0-rc.1 substituted in its disposable install. The mixed fixture uses the framework lockfile. Use only your own trusted local artifacts and release directories. The shared launch test derives its pin from the local build. Production deployments need an independently authenticated pin.

## Reading the samples

Each process gets a free loopback port. The timer runs from immediately before spawn through the full response body. A successful connection ends the TCP timer. A 1 ms retry interval applies. Each sample requires HTTP 200 and the expected response. The page must include all four server-rendered counters. The CRM response must contain an empty contacts array and timestamp. The RSS reading comes from the server PID 200 ms later. It excludes peak and child memory.

The first pass rotates launch order for five rounds. Each JIT launch with a fresh temporary home and extraction directory is followed by another process using that directory. The OS cache is left intact. AOT starts use fresh directories. The directory experiment alternates the two instrumented JIT variants for four more rounds. Results include local output digests. Use a new build directory when repeating.

- `jit` uses the original package CLI. `profile` adds monotonic timing markers to a copy of its generated launcher. Extraction includes materialization and runtime path setup. Server import includes module evaluation, prepare and static plugin setup. The static subset comes from AbsoluteJS startup timings, which round long durations. Do not add it to the import total.
- `directory` shares a pending mkdir promise per destination directory among extraction workers.
- `aot` and `shared` run the standalone and direct shared variants. Direct launch is a diagnostic baseline that bypasses verification.
- `verify0` and `verify1` use instrumented copies of the signed CLI. Each checks the pinned manifest, runtime, program and ABI. The second changes only the SHA-256 read loop to synchronous reads into a reusable 1 MiB buffer per file. The runtime and program columns include file checks. The probe column covers runtime metadata validation. CLI initialization and exec also contribute to first response.

Instrumentation is specific to the pinned distribution. The scripts require a unique match for each edit. Experimental copies are unsigned and stay outside the original package. Do not deploy them.

## Follow-up on the signed package

The [Bun reproduction](bun-repro/README.md) is independent of the framework. To repeat the follow-up with the same prerequisites and unchanged CRM source, use the commands below. Keep each invocation on the same pair of CPUs and run the two measurements sequentially. The extra JSON and HTML files in the updated mixed fixture test raw asset responses. The follow-up uses uninstrumented CLIs throughout. Its launcher digest comes from the local manifest for benchmarking only.

```bash
work=$(mktemp -d)
archive="$HOME/abs/absolutejs/.git/local-receipts/a76df54d27a64f06efdc1badfd66a6ca8d815a77/absolutejs-absolute-0.20.0-beta.631.tgz"
taskset -c 0,2 bash build.sh "$work/build" ~/abs/absolutejs ~/abs/examples "$archive" ~/.bvm/versions/1.4.4/bun followup
cli="$work/build/app/dist/cli/index.js"
taskset -c 0,2 python3 -B followup.py mixed "$work/build/mixed" "$cli" >"$work/mixed.json"
taskset -c 0,2 python3 -B followup.py crm "$work/build/crm-output" "$cli" >"$work/crm.json"
python3 -B report.py "$work/mixed.json" "$work/crm.json"
```

To compare startup verifiers in isolation, add `--compare-launcher /path/to/previous/dist/cli/index.js` to either followup.py invocation. Use the original signed package from 393efd1d and the same dependencies as the new package. Each pair alternates launch order and uses one manifest, runtime and program. The output records both CLI entry hashes. Use the signed archive checksums in build.sh to verify the complete packages.

## JIT static route registration and compression discovery

Use the same Linux prerequisites as above. The comparison uses the same application fixtures, CLI flags, dependencies and four alternating rounds. Each binary gets a fresh extraction directory and an immediate restart per round. The clocks surround the static mount and compression plugin awaits in the server bundle. They exclude work between them. The raw CPU, kernel, hash and process records are in [mixed-static.json](results/mixed-static.json) and [crm-static.json](results/crm-static.json).

```bash
receipts="$HOME/abs/absolutejs/.git/local-receipts"
work=$(mktemp -d)
taskset -c 0,2 bash static-build.sh "$work/build" ~/abs/absolutejs ~/abs/examples \
  "$receipts/a76df54d27a64f06efdc1badfd66a6ca8d815a77/"*.tgz \
  "$receipts/5725b6f8571eedd91f4adad4bbd65be7d1ad2a65/"*.tgz ~/.bvm/versions/1.4.4/bun
for app in mixed crm; do
  taskset -c 0,2 python3 -B static_phases.py "$app" "$work/build/profiles/$app" "$work/build/optimized/$app" >"$work/$app.json"
done
taskset -c 0,2 python3 -B static_routes.py "$work/build"
python3 -B report.py "$work/mixed.json" "$work/crm.json"
```

The signed package digests identify the inputs before instrumentation. Neither signature covers the edited measurement copies. For browser validation use an unmodified package and the matching framework checkout with `scripts/testMixedAot.sh`.

## Matched AOT and JIT compiler comparisons

Use Linux x64 with GNU time, the local patched Bun 1.5 candidate on PATH and a **disposable**, self-linked framework checkout at 5725b6f8 containing the earlier 393efd1d commit. The build scripts write the checkout's `dist` and verify the local framework package digests. They use the 393efd1d mixed fixture for every revision and require identical application source hashes. They reuse the same fixture path and dependencies, recreating the site for each compiler. The two extra opaque fixtures in later browser tests stay out of these timings.

```bash
# Start in compiled-startup.
bench=$PWD
receipts="$HOME/abs/absolutejs/.git/local-receipts"
work=$(mktemp -d)
git clone --no-checkout "$HOME/abs/absolutejs" "$work/framework"
cd "$work/framework"
git switch --detach 5725b6f8571eedd91f4adad4bbd65be7d1ad2a65
~/.bvm/versions/1.4.4/bun install --frozen-lockfile --ignore-scripts
ln -sfn ../.. node_modules/@absolutejs/absolute
export ABSOLUTE_BUILD_WORKERS=2 TELEMETRY_OFF=1
taskset -c 0,2 bash "$bench/aot-build.sh" "$work/artifacts" "$receipts"
taskset -c 0,2 python3 -B "$bench/aot_compare.py" "$work/artifacts" >"$work/paired.json"
taskset -c 0,2 python3 -B "$bench/aot_compare.py" "$work/artifacts" >"$work/repeat.json"
taskset -c 0,2 bash "$bench/jit-build.sh" "$work/artifacts" "$receipts/7ec75915c5a45b06cc54c9522f590040e4bd5ca6/"*.tgz
taskset -c 0,2 python3 -B "$bench/jit_compare.py" "$work/artifacts" >"$work/jit.json"
taskset -c 0,2 bash "$bench/jit-costs.sh" "$work/artifacts" "$receipts"
```

Use only trusted archives from the signed framework builds. The AOT scripts run shared programs directly to isolate startup from launcher verification. Both runs use the same compiled binaries. Each invocation checks a full dynamic response in a fresh temporary home with a fresh extraction directory. JIT also measures reuse of that directory. The build cost columns cover the full CLI invocation and GNU time's maximum resident set. The process memory samples use Linux VmRSS and VmHWM 200 ms after the first response. No URLs, source paths, keys, executables or dependency contents are recorded in the JSON. The fixture input digest is comparable within a build directory because the generated tsconfig contains the checkout path.

## Concurrent extraction and compiler memory

Use a fresh disposable framework checkout at 26dc1059 with dependencies and the self-link from the matched comparison above. Run on Linux x64 with Docker, Chromium and the local patched Bun 1.5 on PATH. Both local signed package archives must be verified first. The script checks their digests, creates a fixed fixture path and moves the generated dist for each sample. Run the commands sequentially.

```bash
# Start in compiled-startup, with framework set to the disposable checkout.
bench=$PWD
receipts="$HOME/abs/absolutejs/.git/local-receipts"
work=$(mktemp -d)
cd "$framework"
export ABSOLUTE_BUILD_WORKERS=2 TELEMETRY_OFF=1
taskset -c 0,2 bash "$bench/parallel-build.sh" "$work" "$receipts"
taskset -c 0,2 bash "$bench/packing-memory.sh" "$PWD" "$work/before/1/site/build" >"$work/packing-memory.txt"
taskset -c 0,2 python3 -B "$bench/parallel_start.py" "$work" >"$work/mixed-parallel.json"
python3 -B "$bench/compile_memory.py" "$work" >"$work/compile-memory.json"
```

The recorded run used a 4 GiB scope limit with 3 GiB memory pressure threshold. It ran the two diagnostic builds after the launch tests. The reproduction script groups all builds together. Raw traces are private. The trace exporter retains only stage labels and memory counters. The isolated packing samples report revision label, number of dependencies, number grouped, elapsed preparation time in milliseconds, process high-water RSS in KiB before digesting outputs, and a digest covering block membership and compressed bytes.

For each executable, three processes share an empty temporary home and two more reuse it. The monitor samples every 5 ms, requires overlapping staging directories on a cold start, checks the ready marker stays stable and rejects leftover staging trees or staging paths in runtime manifests. The JIT check also compares extracted dependency bytes with the build tree. The launch checks use the direct shared runtime and bypass the PAAS verification wrapper. They exercise correctness under contention. Scheduling, simultaneous extraction and cleanup affect all timing samples.

## Angular compiler and vendor memory

Use the Linux x64 environment from the concurrent extraction test. Start with a disposable checkout at 452ed0e6, no dist directory, dependencies installed and the framework self-link in place. Supply the locally verified package archives for 26dc1059 and 452ed0e6. The build script pins both archive digests. The run used two CPUs, a 3 GiB pressure threshold and a 4 GiB limit. Allow room for fourteen fresh site trees and compiled executables.

```bash
# From compiled-startup, set framework to the disposable checkout.
bench=$PWD
work=$(mktemp -d)
cd "$framework"
taskset -c 0,2 bash "$bench/angular-build.sh" "$work" "$HOME/abs/absolutejs/.git/local-receipts"
python3 -B "$bench/angular_memory.py" "$work" >"$work/angular-memory.json"
```

The first eight builds use edited copies of the baseline package for diagnosis. Their signatures cover the original package only. The probe records JavaScriptCore heap size and process memory just before bundling, after the optional collection, and after both bundles finish. The variants use normal parallel scheduling (`base`), collection before vendor bundling (`gc`), sequential bundling (`serial`), both (`gcserial`), or parallel bundling with collection before each cold Angular compile and before bundling (`doublegc`). Numeric suffixes distinguish runs.

The final six builds use untouched packages with built-in diagnostics enabled. The exporter checks the application inputs and hashes every path and file under angular/vendor, including server output. GNU time records wall time and maximum RSS for the CLI. Each trace step gives resident memory at that instant and the compiler process high-water mark so far. The CLI uses --jit for these measurements. Angular still runs its own AOT compiler for production pages and islands. The browser suite then covers JIT, standalone AOT and direct shared AOT.

## Production server entry

Use a fresh, self-linked framework checkout at 21ad466c on Linux x64. Install dependencies with the frozen lockfile and no install scripts. Keep dist absent. The test needs Docker, Playwright Chromium, Node, and the trusted local patched Bun 1.5 runtime on PATH. Verify the two local framework archive signatures before using them. Start from compiled-startup.

```bash
bench=$PWD
work=$(mktemp -d)
cd "$framework"
taskset -c 0,2 bash "$bench/runtime-build.sh" "$work" "$HOME/abs/absolutejs/.git/local-receipts"
# Also run the raw-page check under the supported legacy runtime.
PATH="$HOME/.bvm/versions/1.4.4:$PATH" bash "$bench/runtime-pages.sh"
```

The framework checkout supplies the self-link and manifest. For each revision the script extracts only its pinned dist from the package. The older CLI does not request the new condition. The builds use the same site path, dependencies and fixture inputs. Each pair launches both executables in alternating order. Every fresh launch has its own empty temporary home. The restart immediately reuses that home. The first complete response must include all four framework counters. The final round compares every extracted dependency with its own build tree.

The server byte count includes the inline source map. Angular call sites are counted in the JavaScript text by their diagnostic labels. The packaging checks separately compare named exports and scan all three production entry points. The browser and raw-page tests exercise behavior. See the [measurement results](RESULTS.md#production-server-entry).

## Six-framework production matrix and CRM comparison

Run in a disposable Linux x64 environment with Docker, Node, Playwright Chromium, GNU time, Python 3.11+ and local Bun 1.5.0+absolute.1 on PATH. Use verified local framework packages from a76df54d and 21ad466c. The latter includes the production entry. The fixed [CRM example](https://github.com/absolutejs/examples/commit/859677f56bd6f1636516c5aa550e720e3df08a07) uses a stub CRM adapter and local memory. The measured runs used CPUs 0 and 2, a 3 GiB memory pressure threshold and a 4 GiB scope limit. Run the suites and builds sequentially. Use a fresh output directory for each run.

```bash
# Start in compiled-startup. Set framework and examples to local Git repositories.
set -euo pipefail
bench=$PWD
receipts="$HOME/abs/absolutejs/.git/local-receipts"
candidate=21ad466c30d82790c6130ab4a4f833ecd35d3d31
baseline=a76df54d27a64f06efdc1badfd66a6ca8d815a77
work=$(mktemp -d)
cd "$work"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir app
git -C "$framework" archive "$candidate" | tar x -C app
git -C "$examples" archive 859677f56bd6f1636516c5aa550e720e3df08a07 crm | tar x
(
    cd app
    ~/.bvm/versions/1.4.4/bun install --frozen-lockfile --ignore-scripts
    ln -sfn ../.. node_modules/@absolutejs/absolute
    tar xzf "$receipts/$candidate/"*.tgz --strip-components=1 package/dist
    sed 's@root/src/cli/index.ts@root/dist/cli/index.js@' scripts/testAotFrameworks.sh >../aot.sh
    taskset -c 0,2 bash ../aot.sh >../aot.log 2>&1
    taskset -c 0,2 bash "$bench/framework-suites.sh" ../runs
)
(cd crm && bun add --ignore-scripts "$receipts/$baseline/"*.tgz elysia@2.0.0-rc.1)
taskset -c 0,2 bash "$bench/crm-pair.sh" "$receipts"
taskset -c 0,2 python3 -B "$bench/crm_launch.py" . >crm-production.json
# Save the complete matrix even if individual browser checks fail.
status=0
for version in before after; do
    log=browser.log
    if [[ "$version" == before ]]; then log=baseline.log; fi
    taskset -c 0,2 python3 -B "$bench/crm_browser.py" "$version" app >"$log" 2>&1 || status=1
    taskset -c 0,2 bash "$bench/crm-start.sh" "$version" >"$version-start.log" 2>&1 || status=1
done
python3 -B "$bench/matrix_report.py" . >production-matrix.json
test "$status" = 0
```

The framework integration suites use the candidate source and self-linked dist. The development tests launch the source bootstrap. The isolated AOT script invokes the packaged CLI. CRM uses one dependency installation with the same Elysia pin as the prior CRM benchmarks. Only the installed AbsoluteJS package is replaced between versions. Each compile starts at the same path with a clean copy of the app and matching input checksums. The local dependency path appears in the temporary lockfile. Keep the lockfile, raw logs and binaries private.

The timing harness alternates revision order, rotates the starting mode and validates the empty contacts API response. Fresh runs use a new home, with ordinary filesystem caching. JIT restarts reuse the extraction directory. Shared runs invoke Bun directly without launcher verification. The browser checks use synthetic example.test addresses and fresh in-memory servers. They check for a server-rendered form, the CRM stylesheet, a successful lead submission and a rendered contact without a document reload.

The browser commands exit unsuccessfully on a broken workflow. The report keeps these failures in the historical record, and the unit tests check completeness and consistency of that record. The start checks exercise Angular last so an SSR process exit cannot mask HTML and HTMX.

For a separate diagnosis run `python3 -B "$bench/crm_browser.py" after app --vendor-probe` from the same work directory. Playwright rewrites only the generated Vue and Svelte index imports of their vendor runtimes to the matching compiled graph URL. It verifies that at least one replacement happened per framework and exercises the lead workflow without requiring CSS. This experiment leaves the executable unchanged and is excluded from the compatibility counts.

## CRM production regression

Use the Linux setup above with a clean, installed AbsoluteJS checkout at `f8206aee`, including Playwright and Chromium. Supply a verified local npm package from that revision. The runner checks the archive digest against the recorded build. The examples repository must contain `be13ab95`. The script exports just the CRM from that commit and installs the package with the comparison's Elysia pin. The source checkout keeps its own lockfile.

```bash
# Start in compiled-startup with framework, examples and archive set to absolute paths.
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
cd "$work"
systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G \
  taskset -c 0,2 bash "$bench/crm-regression.sh" "$examples" "$framework" "$archive"
```

The run produces a private working directory with logs and both builds. Only the sanitized `crm-fixed.json` is intended for sharing. The report verifies AOT file digests against the local manifest and records observed artifact hashes. The package signature covers the npm archive. It does not authenticate this browser run or the application executables.

The browser checks now verify the submitted name and email, watch for hydration errors and require the Vue and Svelte vendor requests in compiled modes to share a single graph prefix. The historical vendor probe is separate. The production regression performs no request rewriting. The command fails if server output includes an unhandled rejection or an unexpected nonzero server exit.

## CRM warm builds and standalone AOT repeat

Run these Linux benchmarks sequentially. The scripts require the local signed archives for `a76df54d`, `21ad466c` and `f8206aee` under their full commit IDs. Verify their receipts with the trusted package key first. The runners pin their SHA-256 digests. Put the local Bun 1.5.0+absolute.1 on PATH. Use Bash, Python 3.11+, GNU time and an examples checkout containing the two revisions below.

```bash
# Start in compiled-startup, with examples set to the absolute Git checkout path.
set -euo pipefail
bench=$PWD
receipts="$HOME/abs/absolutejs/.git/local-receipts"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
work=$(mktemp -d)
cd "$work"
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
scope=(systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G taskset -c 0,2)
"${scope[@]}" bash "$bench/crm-warm.sh" "$receipts"
"${scope[@]}" bash "$bench/crm-repeat.sh" "$receipts" "$examples"
"${scope[@]}" python3 -B "$bench/crm_warm.py" . >crm-warm.json
```

Each current compiler/revision starts in the same clean application path, with a copy of a common dependency install and one signed framework archive. The next compile retains the output directory, caches and previous output files. The third changes the shared tagline. Each compile starts a new process. Clean refers to project state. The OS page cache and package cache are left intact. AOT produces standalone and shared files in one command. The script preserves every output before overwriting the same filename. It checks input hashes, verifies AOT files and runtime against the local manifests, then loads React, Vue and Svelte directly from each standalone, shared and JIT output and verifies the expected tagline and form. These checks cover server rendering. The separate browser suite covers hydration.

The historical run rebuilds the two packages on the original CRM commit `859677f5` to revisit the earlier four pairs. Startup groups use 48 paired launches each. Within each six-round block every permutation of the three groups runs once, in seeded random order. Baseline and candidate alternate first position within each group. Each process starts in an empty home and temporary directory. Timing ends at the first complete response from the empty contacts API, which must pass schema checks. The runner reads process memory 200 ms later. Timing includes OS file caching. It excludes browser work and initialization from persistent application data.

Keep raw logs, binaries and local dependency paths private. To report a new run, review the sanitized JSON before copying it into `results/crm-warm.json`. From compiled-startup, run `python3 -B crm_stats.py` and `python3 -B -m unittest`. The recorded package signatures cover npm archives only. Application output digests and measurements are unsigned observations.

To check the initial unchanged JIT result, run `"${scope[@]}" python3 -B "$bench/crm_jit_repeat.py" . >crm-jit-repeat.json` after the commands above. Each project's last build includes the tagline edit. The script moves those trees back to their original build path in alternating order and compiles without further edits. It collects four pairs, then checks all eight outputs for the edited content. Keep this follow-up separate from the first unchanged rebuild. Review its summary JSON alongside the first run before recording results.

## Linux CRM socket phases and local AOT reuse

Use WSL2 or Linux x64 with glibc, GNU time, GCC, Python 3.11+, OpenSSL and the patched Bun 1.5.0+absolute.1 first on PATH. Use trusted, locally verified archives under `$receipts/<commit>/*.tgz`. Set `examples` to the examples checkout and `app` to an AbsoluteJS checkout with Playwright and Chromium installed. Start in this directory. The commands use disposable directories outside the project.

```bash
bench=$PWD
export ABSOLUTE_BUILD_WORKERS=2 TELEMETRY_OFF=1
cd "$(mktemp -d)"
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
(cd crm && bun add --ignore-scripts "$receipts"/a76df54d*/*.tgz elysia@2.0.0-rc.1)
mv crm/node_modules modules
mv modules/@absolutejs/absolute base
mv crm template
bash "$bench/listen-build.sh" "$receipts"
gcc -Wall -Wextra -Werror -O2 -fPIC -shared "$bench/listen-probe.c" -o probe.so -ldl
python3 -B "$bench/listen_probe.py" . >listen.json
python3 -B "$bench/listen_probe.py" . --retained >listen-retained.json
cd "$(mktemp -d)"
bash "$bench/crm-reuse.sh" "$receipts"/63bf76e5*/*.tgz "$examples" "$app"
python3 -B "$bench/crm_reuse.py" . "$receipts"/63bf76e5*/*.tgz >crm-reuse.json
```

Run under a two-CPU affinity and 4 GiB memory limit to match the recorded setup.
The probe uses LD_PRELOAD on the local test servers only. The retained run seeds
one separate archive per build. Run `python3 -B listen_stats.py` in the benchmark
directory to summarize committed results. Keep the temporary key, builds and raw
logs local and discard them after collecting results.

## Batched archive writes and prerendered native worker reuse

Use the same capped Linux environment as the CRM socket probe above. Supply
absolute paths to the signed local package receipts and examples checkout.
Each script requires a fresh working directory. The worker fixture additionally
needs a C compiler and glibc. Keep the key and binaries private.

```bash
bench=$PWD
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
cd "$(mktemp -d)"
bash "$bench/archive-build.sh" "$receipts" "$examples"
gcc -Wall -Wextra -Werror -O2 -fPIC -shared "$bench/listen-probe.c" -o probe.so -ldl
python3 -B "$bench/archive_probe.py" . >archive.json
cd "$(mktemp -d)"
bash "$bench/native-reuse.sh" "$receipts"/b291a57f*/*.tgz
bash "$bench/timed-reuse.sh"
python3 -B "$bench/native_results.py" . "$receipts"/b291a57f*/*.tgz >native-reuse.json
```

Run `python3 -B archive_probe.py` without arguments from this directory for
the checked-in measurements. The native fixture renames the project out of the
way for each runtime check. The build reads a local content file outside the
project to model a changing content service. Only the HTML it renders enters
the package. The runtime has no content path and would display “runtime” if
it regenerated either page. Delete the disposable directories after use.

## Linux CRM sustained load and memory

Run on a quiet Linux x64 glibc host with Bun 1.5.0+absolute.1 first on PATH.
Use Python 3.11+, Go 1.22+, GNU tar, taskset, a user systemd session and
the verified local packages from the archive comparison. Check CPU topology
first. This fixture pins the server to CPUs 0 and 2 and the Go client to 4
and 6 on four distinct physical cores. The shell variables below are absolute
paths. Start from this directory.

```bash
bench=$PWD
work=$(mktemp -d)
go test crm-load.go crm-load_test.go
go build -o "$work/client" crm-load.go
cd "$work"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G taskset -c 0,2 bash "$bench/archive-build.sh" "$receipts" "$examples" --load
systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G taskset -c 0,2,4,6 python3 -B "$bench/crm_load.py" . >load.json
cd "$bench"
python3 -B crm_load_stats.py
python3 -B -m unittest
```

The stats command reads the committed results. To inspect a new run,
use `python3 -B -c 'import json,sys,crm_load_stats as s;print(json.dumps(s.summary(json.load(sys.stdin)),indent=2))' <"$work/load.json"`.
Completed samples in the scratch directory are reusable only with matching
binary digests and the same host, harness and settings. Use a fresh directory
when any input changes. Keep binaries local and remove the disposable
directory after saving results. No external service or database is used.

For the separate browser checks, use the AbsoluteJS checkout with Playwright
and Chromium installed. Run once after the measurements with the same Bun on
PATH and `app` set to the absolute checkout path.

```bash
mkdir "$work/smoke-bin"
ln -s ../jit/site "$work/smoke-bin/jit"
ln -s ../after1/site "$work/smoke-bin/aot"
ln -s ../after1/site.aot "$work/smoke-bin/aot.aot"
python3 -B crm_browser.py "$work/smoke-bin" "$app"
```

The eight HTTP/1.1 clients each issue one request at a time. The driver checks
the status and consumes the full body. It validates empty contacts and an
integer cursor on the API, and lead capture text, a form and a closing HTML
tag on pages. Failed responses abort the run. SSR and HTML/HTMX each cycle
through routes in a fixed order with staggered starting positions. Reported
latencies include loopback transport, queuing and body reads. They exclude
the subsequent client validation. The load generator is closed-loop, so
these figures describe a fixed concurrency and do not predict queue growth
at a fixed arrival rate.

To split the standalone executable mappings further, run a separate Linux
pass with binutils installed and the original work directory intact.

```bash
systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G taskset -c 0,2 python3 -B crm_mappings.py "$work" >"$work/mappings.json"
python3 -B crm_mappings.py
```

The second command summarizes committed samples. The script reads the ELF
`.bun` section offset from each binary and groups its Linux smaps entries
by file offset and execute permission. A mapping crossing the boundary
fails the check. The counts describe resident pages by mapping and do
not distinguish executed instructions from pages faulted in together.

For a shorter dynamic SSR repeat, run the next command after other probes
have finished. The script uses eight alternating pairs of fresh standalone
servers with only an API probe before the SSR warm-up. The final command
prints the committed results as JIT median, AOT median, median paired
change (AOT minus JIT), lower and upper sign interval bounds, and count
of positive changes.

```bash
systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G taskset -c 0,2,4,6 python3 -B crm_ssr_pairs.py "$work" >"$work/pairs.json"
python3 -B crm_ssr_pairs.py
```

## Isolating the CRM API difference

Use the Linux prerequisites and CPU topology from the sustained load test.
Set `examples` to the examples checkout and `receipts` to the directory of
verified local AbsoluteJS npm packages. Start in this directory with patched
Bun 1.5.0+absolute.1 first on PATH. The Git archive extracts only the example
at the pinned commit. The build scripts require a fresh scratch directory.

```bash
bench=$PWD
work=$(mktemp -d)
cd "$work"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
limits=(--user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G)
systemd-run "${limits[@]}" taskset -c 0,2 bash "$bench/api-build.sh" "$receipts"/b291a57f*/*.tgz
systemd-run "${limits[@]}" taskset -c 0,2 bash "$bench/api-controls.sh"
go build -o client "$bench/crm-load.go"
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/api_pairs.py" . --smoke
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/api_pairs.py" . >api.json
cd "$bench"
python3 -B api_stats.py
python3 -B -m unittest
```

The stats command reads the committed run. To inspect the new run use
`python3 -B -c 'import json,sys,api_stats as s; print(json.dumps(s.summarize(json.load(sys.stdin)),indent=2))' <"$work/api.json"`.
The client validates all timed responses. A separate preflight checks JSON,
the HTMX branch and, where applicable, the plugin mode. Keep binaries and
raw compiler logs local. Discard the scratch directory after saving results.

For an in-process diagnostic, continue in the same scratch directory after
the HTTP run. This pass uses a copy of the generated minimal server bundle
and writes separate test executables. Never deploy those test executables.
The script expects the exact generated entry from the pinned compiler.
The absolute paths and environment from the previous block still apply.

```bash
cd "$work"
limits=(--user --scope -p MemoryHigh=768M -p MemoryMax=1G -p MemorySwapMax=256M)
systemd-run "${limits[@]}" taskset -c 0,2 bash "$bench/api-dispatch.sh"
systemd-run "${limits[@]}" taskset -c 0,2 python3 -B "$bench/api_dispatch.py" . >dispatch.json
cd "$bench"
python3 -B api_dispatch.py
```

The summary prints the committed medians for JIT and AOT, then the paired
absolute change, percentage change, and lower and upper sign interval bounds
for that percentage. Each new process runs one case. Omission cases restore
the original Elysia registration method after preparing the minimal app and
require exactly one matching plugin. The wrapped cases model the compiled
dynamic fallback with empty page and asset tables and a resolved fetch
promise. The measurements include creating a Request and parsing the JSON
response. They exclude the network, server startup and routing to actual
embedded assets.

The main diagnostic uses 100,000 warm-up and 60,000 measured calls per
process. To reproduce the pilot, pass `--pilot` to `api-dispatch.sh` and
repeat the Python run with a separate output file. That version warmed up
for 3,000 calls and measured 12,000. The two runs have different executable
hashes. Keep them separate when summarizing.

### Comparing the 404 hook on Linux

Use the same patched runtime, pinned CRM checkout and verified receipt
directory as in the API isolation run above. The optional `hooks` argument
selects the SHA-256 of the candidate tarball. Each build runs in a fresh
directory. Keep the archives, generated source and binaries local.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
limits=(--user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G)
go build -o "$work/client" crm-load.go
cd "$work"
for revision in old new; do
  mkdir "$revision"
  (
    cd "$revision"
    ln -s ../client
    git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
    args=("$receipts"/b291a57f*/*.tgz)
    if [[ $revision == new ]]; then args=("$receipts"/e85f4c56*/*.tgz hooks); fi
    for step in api-build api-controls api-dispatch api-trace; do
      systemd-run "${limits[@]}" taskset -c 0,2,4,6 bash "$bench/$step.sh" "${args[@]}"
      args=()
    done
  )
done
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/api_missing.py" .
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/api_hooks.py" . >measured.json
cd "$bench"
python3 -B -c 'import json,sys,api_hooks as h; print(*h.summarize(json.load(sys.stdin)),sep="\n")' <"$work/measured.json"
python3 -B api_hooks.py
python3 -B -m unittest
```

The last two commands use committed data. The columns in the summary are
case, mode, metric, baseline median, candidate median, median paired
percentage change and its sign interval. Times are in microseconds. Memory is in MiB. The peak is the process
RSS high-water mark and anonymous memory is sampled at the end.
The schedule alternates which revision runs first for each case and
mode. The driver checks the dependency lock, binary hashes, response
shape, plugin status and request counts.

For compiler diagnostics only, run the following inside `old/controls`.
The first command can produce tens of megabytes of private source excerpts.

```bash
bun build --compile --production --aot --explain=json dispatch.js --outfile ../explain >../explain.log 2>&1
grep '^{"rank":' ../explain.log | jq -c 'select(.file | endswith("dispatch.js")) | [.rank,.line,.reason]'
```

The separate `api-trace.sh` probe reads the handler emitted at runtime
by Elysia 2.0.0-rc.1. It inserts a diagnostic into a copy of the prebundle
and prints which operations appear in the generated contacts route.
Recheck the source anchors and operation names when upgrading Elysia.

### Linux CSRF protocol lookup and CRM comparison

Use the same Linux prerequisites as the 404 hook test, including the
pinned patched Bun on PATH. Set `examples` and `receipts` to absolute
paths. Verify the two signed local packages first. The harness checks
their pinned archive hashes during installation. Use a fresh directory
and keep the private binaries and compiler output local.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
limits=(--user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G)
go build -o "$work/client" crm-load.go
cd "$work"
for revision in old new; do
  mkdir "$revision"
  (
    cd "$revision"
    ln -s ../client
    git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
    args=("$receipts"/e85f4c56*/*.tgz hooks)
    if [[ $revision == new ]]; then args=("$receipts"/8666f685*/*.tgz protocol); fi
    for step in api-build api-controls api-dispatch; do
      systemd-run "${limits[@]}" taskset -c 0,2,4,6 bash "$bench/$step.sh" "${args[@]}"
      args=()
    done
  )
done
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/crm_protocol.py" . >measured.json
cd "$bench"
python3 -B -c 'import json,sys,crm_protocol as p; print(*p.summary(json.load(sys.stdin)),sep="\n")' <"$work/measured.json"
python3 -B crm_protocol.py
python3 -B -m unittest
```

The last two commands read committed evidence. In the output, `jit`
and `aot` compare old to new within a mode. The `gap` rows compare
JIT to AOT on the new revision. The columns after the metric give the
two medians, paired median percentage change and sign interval endpoints.
`wall`, `cpu` and `p95` are microseconds per request and `peak` is the
process RSS high-water mark in MiB. The four omission cases use disposable
direct-call diagnostics. Never disable the corresponding hooks for deployment.

### Elysia rc.13 matched dispatch

The `dispatch` preset pins AbsoluteJS `c71b1f74` and Elysia
`2.0.0-rc.13`. The earlier presets keep their original pins so the
old measurements remain reproducible. Use patched Linux x64 Bun
1.5.0+absolute.1 on PATH, the examples checkout and a verified local
package receipt as above. Keep the generated sources and executables local.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
cd "$work"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
limits=(--user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G)
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
systemd-run "${limits[@]}" taskset -c 0,2,4,6 bash "$bench/api-build.sh" "$receipts"/c71b1f74*/*.tgz dispatch
systemd-run "${limits[@]}" taskset -c 0,2,4,6 bash "$bench/api-controls.sh"
systemd-run "${limits[@]}" taskset -c 0,2,4,6 bash "$bench/dispatch-shape.sh"
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/shape_pairs.py" . >measured.json
cd "$bench"
python3 -B -c 'import json,sys,shape_pairs as p; print(*p.summary(json.load(sys.stdin)),sep="\n")' <"$work/measured.json"
python3 -B shape_pairs.py
python3 -B -m unittest
```

The final two commands read committed data. A dynamic or embedded row
compares JIT with AOT. A jit or aot row compares dynamic with embedded
in that mode. The five numeric columns are the two median times in
microseconds per call, the median paired percentage change, and its
lower and upper sign interval endpoints.

The diagnostic edits a disposable prebundle after route inference. It
captures the generated JavaScript and binding list for the contacts
route, then includes that same function in both binaries. Each process
selects either the normal Elysia factory or the embedded function. It
checks exact generated source equality at binding time. The dynamic
factory is still constructed during warm-up in both cases. The results
therefore concern warmed execution, excluding factory creation cost.
Empty callbacks are test controls only. Never deploy these binaries.

### Elysia route capture on CRM HTTP and SSR

Use the same patched Bun, checkout and local signed receipts as in the
matched dispatch experiment above. Run these commands in this directory.
The `routes` preset enables `compile.elysiaAot` in a disposable example.
No source in the examples repository is edited.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
limits=(--user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G)
go build -o "$work/client" crm-load.go
cd "$work"
for revision in old new; do
  mkdir "$revision"
  (
    cd "$revision"
    ln -s ../client
    git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
    args=("$receipts"/c71b1f74*/*.tgz dispatch)
    if [[ $revision == new ]]; then args=("$receipts"/0372f51f*/*.tgz routes); fi
    systemd-run "${limits[@]}" taskset -c 0,2,4,6 bash "$bench/api-build.sh" "${args[@]}"
  )
done
systemd-run "${limits[@]}" taskset -c 0,2,4,6 python3 -B "$bench/route_pairs.py" . >measured.json
cd "$bench"
python3 -B -c 'import json,sys,route_pairs as p; print(*p.summary(json.load(sys.stdin)),sep="\n")' <"$work/measured.json"
python3 -B route_pairs.py
python3 -B -m unittest
```

The last two commands read committed data. The output gives the case,
metric, reference build, reference and captured medians, median paired
percentage change and sign interval endpoints. CPU and p95 use microseconds
per request, peak uses MiB. The Python harness checks that the dependency
lock matches outside the framework package, verifies both AOT manifests
against their binaries, rejects logged Elysia replay failures and compares
hashes before and after load. A separate diagnostic copy of the prebundle
records successful handler reconstruction for the measured routes. The
probe relies on the pinned Elysia implementation. Update the source
anchor and recheck the dispatch path before changing versions.

### Elysia AOT framework and native compatibility

Start in this directory with an isolated AbsoluteJS checkout at
`0372f51fc5e7341842529b0e368dbf5d47989072`. Set `app` to its absolute
path and `archive` to its verified signed npm tarball. Use Bun 1.4.2 to
install the frozen lockfile in that checkout, then put the patched Linux
x64 Bun 1.5.0+absolute.1 first on PATH. The harness requires a self-link
at `node_modules/@absolutejs/absolute`, Docker with a local
`node:22-bookworm` image, Node with WebSocket support, Playwright Chromium,
a C compiler, Rust and Cargo. The native package fixture installs fresh
dependencies. Retain private logs outside the repository.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
cd "$app"
tar xzf "$archive" --strip-components=1 package/dist
systemd-run --user --scope -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=1G \
  taskset -c 0,2,4,6 bash "$bench/route-matrix.sh" "$archive" "$work/logs"
cd "$bench"
python3 -B -m unittest
```

The runner checks the installed distribution against the archive and uses the compiler's own fixture generators from this revision.
It enables route capture in disposable copies and uses the packaged CLI.
The mixed site also exercises JIT. The HTML and HTMX test starts fresh
processes with and without an extra runtime hook. The native test adapts
the packed package acceptance test, omits optional dependencies and checks
for the generated registration module. The analyzer rejects missing formats,
unexpected Elysia warnings and skipped native checks. The intentional
fallback is matched inside the markup container. The summary is unsigned
test evidence and contains no executables, application code or credentials.

## CRM tree shaking and runtime trimming

Use Linux x64, the local patched candidate first on PATH, and the official
`@oven/bun-linux-x64@1.5.0` binary in a separate directory. Set `stock` to
its absolute path. Verify the signed beta package from AbsoluteJS commit
`0372f51fc5e7341842529b0e368dbf5d47989072` and set `archive` to its absolute
path. Run from compiled-startup with the same prerequisites as the browser
suite. The two build scripts pin the archive and runtime hashes.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
cd "$work"
git -C "$HOME/abs/examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
bash "$bench/api-build.sh" "$archive" routes
bash "$bench/size-probe.sh" "$stock" "$HOME/abs/absolutejs"
```

Run sequentially inside a memory-limited scope. This takes several GiB of
disk. Keep the temporary builds and raw trim reports private. The preload
changes Bun.build options in memory. The unshaken run disables tree shaking
for inline-map Bun server builds and both final AOT builds. The stock trim
run changes only standalone compilation and requests the trim explanation.
The stock control runs without the preload. Both stock runs use the same
dependency template and the browser test launches both formats directly.
The size check verifies each pair against its local manifest. The signed
npm package authenticates the CLI archive only.

For a separate Linux release check, run
`bash /path/to/compiled-startup/trim-capability.sh /path/to/bun` in a fresh
directory for each compiler. It builds and executes a minimal program both
ways and requires an explanation and a smaller trimmed executable. The
original patched candidate fails this check with `NoTrimTable`.

## Matched Linux patched runtime rebuild

Use the same CRM checkout, original candidate on PATH and signed package
as in [the size probe](#crm-tree-shaking-and-runtime-trimming). Stop after
`api-build.sh` with the routes option. Set `updated` to the absolute path
of the new binary extracted from the authenticated Linux archive. Verify its
[signed record](https://github.com/absolutejs/patched-bun/tree/ed0ba946e6fca391fc41b263c0034b834ceaa5c7/evidence/1.5.0%2Babsolute.1)
first. The two runtimes share a revision string.

```bash
bash "$bench/compare-trimmable.sh" "$updated" "$HOME/abs/absolutejs"
```

The probe keeps the original template, compares production server JS
byte-for-byte, checks each manifest against the correct runtime and both
artifacts, and runs six Chromium workflows per format on each pair. Keep
the working directory private. Only share the reviewed size summary after
the command succeeds. The signed runtime record covers the Bun archives.
The CRM binaries and browser measurements are local observations.

## Native workers and plugin compatibility under trim

Use the verified Linux trimmable candidate and an isolated AbsoluteJS
checkout at `0372f51fc5e7341842529b0e368dbf5d47989072` with frozen
dependencies and the signed package dist, as in the route matrix.
Set `bench` to this directory and `archive` to the verified package.
Run sequentially in the same 4 GiB scope. Use a fresh private work directory.

```bash
work=$(mktemp -d)
bash "$bench/trim-runner.sh"
python3 -B "$bench/trim-plugins.py" "$work/plugins"
for mode in jit worker default trim; do
    status=0
    bash "$bench/route-native.sh" "$archive" "$mode" >"$work/$mode.log" 2>&1 || status=$?
    echo "$mode $status"
done
```

The default and trim native controls currently fail. Check the first
failing route and both launch markers. A nonzero exit alone is inconclusive.
Worker mode retains `run` and `interpreter`. AOT modes launch the shared
program first and verify its tamper rejection before the standalone.
JIT uses the same packed fixture without AOT registration capture.

The plugin fixture injects an adapter through `compile.plugins`. Bundled
mode compiles the adapter implementation into the program. The other
modes supply the module after the build. Only the three disk modes set
`aotAllowCodeFromDisk` for the trusted test file. Keep the directory private
and do not use these preloads for deployment. Each variant launches copies
of both formats after deleting its source directory. API checks exercise
actual calls, since a removed feature may still have a visible name.

The plugin probe reports all cases before returning nonzero for any
unexpected API results. On this candidate the five disk-trim calls fail.
The default and late controls expect the disk module to be unavailable.
A missing module in disk-control or disk-allow is a failure. The unit
formatter runs last because a missing ICU resource can end the process.

## Bundled Compute process workers

Use the Linux trimmable runtime above, the signed beta package at
`c17bfed5eaef49070814bb38a4a1a9d07a81aba8` and an isolated checkout
of that same AbsoluteJS revision. With frozen dependencies installed,
run these from the checkout. The explicit trim run is diagnostic only.
The default mode uses the unmodified release CLI.

```bash
set -eu
for mode in default jit trim; do
    bash "$bench/route-native.sh" "$archive" "$mode"
done
work=$(mktemp -d)
cd "$work"
git -C "$HOME/abs/examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
bash "$bench/api-build.sh" "$archive" process-workers
ln -s crm-aot/site aot
ln -s crm-aot/site.aot aot.aot
ln -s crm-jit/site jit
python3 -B "$bench/crm_browser.py" . "$HOME/abs/absolutejs"
stat -c '%n %s' crm-aot/site crm-aot/site.aot
```

The native fixture compares the worker PID with the server PID, calls a
native library from a process, checks two Intl operations and rejects an
attempt to enter the standalone worker without IPC. Retain the earlier
compatibility instructions for reproducing the pre-fix failure.

## Isolated ICU unit formatting regression

Run `bash trim-icu.sh /absolute/path/to/bun` on Linux x64. The script
creates a private directory, compiles a tiny host, writes the trusted
plugin after compilation and runs four variants in separate processes.
It requires no npm packages. The last case propagates exit 70 on Bun
1.5.0. A future build passes if the last call succeeds or reports a
catchable removed feature and all three controls pass. Check the printed
diagnostic before attributing a failure to [Bun #51921](https://github.com/oven-sh/bun/issues/51921).

## Compiled production diagnostics and shutdown

Use the Linux x64 runtime and package digests in RESULTS.md. In a clean
checkout of the indicated AbsoluteJS commit, install the frozen dependencies
and extract the verified local package. The fixture imports the framework
through its self-link. Keep the output private, including compiler logs.

```bash
set -euo pipefail
# Set bench to this compiled-startup directory and archive to the verified tarball.
bun install --frozen-lockfile
tar xzf "$archive" --strip-components=1 package/dist
mkdir -p node_modules/@absolutejs
test -e node_modules/@absolutejs/absolute || ln -s ../.. node_modules/@absolutejs/absolute
test "$(realpath node_modules/@absolutejs/absolute)" = "$PWD"
work=$(mktemp -d)
bash "$bench/debug-build.sh" "$work/fixture"
python3 -B "$bench/debug_probe.py" "$work/fixture" >"$work/results.jsonl"
for mode in default jit; do
    bash "$bench/route-native.sh" "$archive" "$mode"
done
```

For the six-page CRM use the previous pinned example and browser commands
with `production-debug` as the second argument to `api-build.sh`.
The diagnostic probe launches each output in a fresh directory. The shared
program uses a trusted local runtime directly. Only the child receives
signals, after the request handler logs its start. Normal SIGTERM has a
350 ms readiness window. SIGINT skips the window. The long handler exceeds
the two-second drain budget, or receives a second SIGTERM during grace.
The JSON lines contain check outcomes. Keep raw stacks and artifacts local.

## Relocation and runtime configuration

Use the verified Linux x64 runtime, package and revision in RESULTS.md.
Prepare a clean framework checkout, frozen dependencies, extracted package
and self-link as in the production diagnostics instructions. From that
checkout run the following with the patched Bun on PATH.

```bash
set -euo pipefail
work=$(mktemp -d)
bash "$bench/relocate-build.sh" "$work/release"
python3 -B "$bench/relocate_probe.py" "$work/release" >"$work/checks.jsonl"
```

The build writes a JIT binary and two AOT pairs. Only the second pair
permits loading code from disk. The script moves the original source tree
away before the probe. Each launch uses a fresh working directory with
spaces in its name, no application dependencies, and a separate HOME and
TMPDIR. Each shared launch uses the framework CLI with the manifest pin
saved during the local build, the shared program and the exact runtime.
The manifest does not authenticate the test settings or the plugin.
Use only disposable, operator-controlled inputs.

Cold shutdown opens a TCP connection without sending an HTTP request.
For the other cases a stylesheet request precedes three concurrent
requests for readiness, the configured label and a lazy module. Then
the probe invokes the plugin twice, repeats the label request and asks
for an unknown route. The status arrays follow this order starting with
readiness. A final stylesheet request checks that embedded assets still
work. The probe exits nonzero on any unexpected check. Keep the build
directory and raw logs private.

## Compiled observability

Use the signed framework checkout and patched Linux x64 Bun identified
in RESULTS.md. Install frozen dependencies and extract the verified
package as described under compiled production diagnostics. From the
checkout with the package self-link, run the following.

```bash
set -euo pipefail
work=$(mktemp -d)
bash "$bench/observe-build.sh" "$work/site"
python3 -B "$bench/observe_probe.py" "$work/site" >"$work/checks.jsonl"
```

The fixture enables batched JSON access logs and adopts IDs from
`x-edge-id`. The app registers a local in-memory tracer and an error
reporter. The tracer uses the OpenTelemetry span interface and an
independent application async context. No external collector is used.
The first wave races ten HTTP requests through lazy startup, including
two simultaneous React shell failures, two successful renders, one
custom error and two invalid or absent proxy IDs. Later requests exercise
a synchronous Suspense fallback and a delayed boundary failure. SIGTERM
arrives during a slow handler, followed by a readiness check during grace.
The probe compares each access record to the client response by request
ID, path and status without assuming completion order. The default
internal probe exclusion and the launcher-served stylesheet are checked
separately. The shared launch uses the CLI with the digest saved at build
time and the exact runtime. Keep the scratch directory private because
the server logs include synthetic exception stacks.

## Linux native dependency audit

The [audit report](RESULTS.md#linux-native-dependency-audit) identifies
the exact local framework archive and runtime. Start from a clean checkout
of that framework revision with frozen dependencies. Put the matching
patched Bun on PATH. Use Linux x86-64 with glibc, a C compiler, Node-API
headers (tested with Node 26.14.0), Cargo and Rust, readelf, Bubblewrap,
user namespaces, and Python 3.11 or newer at /usr/bin/python3. The layout
assumes /lib/x86_64-linux-gnu. Run in a private scratch directory.

```bash
set -euo pipefail
# bench is the absolute path to compiled-startup. archive is the verified tarball.
export NODE_INCLUDE="$HOME/.nvm/versions/node/v26.14.0/include/node"
work=$(mktemp -d)
bash "$bench/native-audit.sh" "$archive" "$work/native"
```

The script builds the native package fixture sequentially and preserves
the original assertions. It adds a Node-API module, copies each local
output before the original app is removed, then runs two matrices.
The static variant changes only the fixture configuration. Keep the
binaries, extraction trees and raw logs private. Only artifacts.json
and explicit.json contain the aggregate results for review.

The outer namespace keeps the test server on private loopback. Each
server sees a new read-only filesystem with a private process namespace,
device files, six individually mounted host libraries, a copy of the
application and a test-specific temporary directory. The missing-GCC
case supplies five libraries. The client, compilers and repository stay
outside the server filesystem. The test checks the local AOT manifest
against the runtime and both outputs before using the raw shared-program
loader. This is a local consistency check. Use the independently pinned
`run-aot` launcher for deployment.

A nonzero exit from the driver means an assertion failed. Inspect the
local log for that mode and case. A working /dev/null is required because
process workers discard stdin. An early test mount denied reads on the
device, which caused EACCES during posix_spawn. The runner binds the
device explicitly. No shell or system Bun was needed to fix that failure.

For the [prerender capture regression](RESULTS.md#implicit-prerender-capture),
run the same command with the fixed framework checkout and its matching
verified package. The runner selects the regression check by commit and
rejects any Elysia route drift warning, including in the implicit case.
The older revision retains its original behavior so it can reproduce the
failure. Compare the `drift` and `http_checks` fields per case.

## Compiler pipeline audit

See the [pipeline audit](COMPILER_PIPELINE.md) for the pinned listener probe, directory traversal experiment and recommended order of work.
