# Compiled startup on Linux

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
