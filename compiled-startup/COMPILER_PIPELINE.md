# AbsoluteJS compiler pipeline audit

2026-12-30 · WSL2 Linux x64 · [AbsoluteJS 48b10d40](https://github.com/absolutejs/absolutejs/tree/48b10d40d52be05b76b7c55adf522264f92dd7d4) · patched Bun 1.5.0+absolute.1

**Historical finding.** See the [executable follow-up](#compiled-page-dispatch-on-linux) for the fix. At the audited revision, both AOT formats and JIT
share a listener that can return a captured document for a form submission
or a route-data read. Elysia route capture cannot correct a response that
leaves the listener before Elysia runs. Keep the existing default and
`--jit` while testing the fix.

## Request behavior

The [probe](compiler-pipeline.js) runs the listener's actual fetch body and
page helpers from the pinned template. It provides one synthetic HTML
file, an empty asset table and a runtime callback returning a marker.
The runtime column describes who must handle the request. The callback
does not implement a real form action or route-data protocol.

| Request | Required handler | Observed handler |
| --- | --- | --- |
| GET document on a plain captured page | Embedded page allowed | Embedded page |
| POST to the same page | Application | Embedded page |
| GET with Accept application/vnd.absolute.route+json | Application | Embedded page |
| GET on an uncaptured route | Application | Application |

[Launcher](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/cli/scripts/compile.ts#L1485-L1521)
looks up the URL with its query, then the pathname alone. It returns
the HTML immediately on a hit. The [production handler](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/core/prepare.ts#L1451-L1515)
checks method, representation, form state, locale and freshness.
[Capture](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/core/prerender.ts#L550-L567)
records a file path alongside separate metadata. The launcher's page
table only carries paths. A file existing is insufficient evidence that
the response is valid for every request.

This is an isolated source reproduction. The [earlier native matrix](RESULTS.md#implicit-prerender-capture)
validated ordinary GETs and the server suites exercised guards and
revalidation separately. Neither establishes compiled page parity.
The earlier hook fix still matters when the application receives a request.

### First change and acceptance criteria

1. Give the compiled listener and production renderer a shared decision
   for serving a captured document. Route writes and requests for data,
   form state or fresh renders to the application. Ensure an application
   decision cannot fall through to the generic asset lookup for that page.
2. Keep request-dependent pages in the application by default. Account for
   middleware, guards, partial rendering, locale, nonces, revalidation,
   cache validators, base paths and rewrites. Require positive evidence
   before serving a page directly. Keep runtime sidecars private. Preserve
   lazy startup for eligible public immutable content.
3. Compile a real fixture under JIT, standalone AOT and shared AOT.
   Assert the POST side effect exactly once, the requested JSON body and
   content type, HEAD semantics, guard decisions, on-demand and timed
   refresh, partial content, response headers and ordinary dynamic SSR.
   Compare to the production server, including a cold first request and
   a repeated request. Test browser hydration and submission after relocation.
   Track first document and first application response separately.
4. Keep this historical probe pinned. Add passing behavior tests in
   AbsoluteJS and record a new executable matrix before closing the issue.

## What runs when

All compiler line numbers refer to [compile.ts](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/cli/scripts/compile.ts).

| Phase | Current work | Implication |
| --- | --- | --- |
| Assets, 1973–2025 | Initialize optional reuse tracking, run the production asset build, prepare the client graph, order the manifest for reuse. | A native cache hit still runs front-end work. Preserve browser bundles, URLs, integrity and hydration. |
| Server, 2043–2224 | Resolve islands, optionally evaluate the app in a child for Elysia capture, bundle the production entry, rewrite Angular vendor imports, emit Compute files. | Record module and worker edges here. Keep application evaluation, plugin order and environment-dependent registration observable. |
| Pages, 2226–2290 | Start the bundled server for capture, default to all routes, record successes and warnings, then rebase maps. JIT alone copies and rewrites runtime packages. | Determine page policy after capture. A failed or skipped render needs a live route. |
| Entry, 858–1110 and 2318–2344 | Walk output, classify files, build literal lazy imports for emitted SSR modules, hash and deduplicate files, prepare payloads, emit separate asset and page tables. | Reuse these inventories. Preserve the distinction between browser assets, server imports and files required by native or application code. |
| Native builds, 2355–2420 | [Pair builder](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/cli/compileAot.ts#L30-L88) checks reuse, builds standalone then shared, hashes outputs and runtime, publishes manifest last. | Keep builds sequential. Standalone can have a different entry for process workers. A manifest digest needs an independent trust anchor. |
| Before listen, 1430–1464 | Await asset archive, load TLS, and for native tasks materialize and verify Compute files. | Separate fresh archive from retained archive and cold extraction from warm extraction. Preserve checks before bind and use. |
| First dynamic request, 1278–1428 | Share one initialization promise. Extract if needed, relocate manifests, set environment and working directory, install lazy page registry, import server and wire WebSockets. | Listening alone does not measure readiness for SSR. Preserve initialization failure reporting, shutdown and concurrent first requests. |
| Application preparation | [prepare.ts](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/core/prepare.ts#L944-L1145) reads config, manifest and conventions, assembles plugins, walks the prerender directory and loads revalidation support when applicable. | Immutable metadata may be indexed. External page stores and runtime changes still need live lookup. |

## Where to spend optimization time

These priorities use prior Linux results from different revisions. They
are directions for experiments, not predictions for this source revision.

1. **Measure dynamic dispatch after fixing parity.** [CRM capture measurements](RESULTS.md#elysia-route-capture-on-linux-crm)
   showed API peak RSS of 282.1 MiB JIT, 109.2 MiB AOT and 107.3 MiB
   with capture. Captured API throughput trailed JIT in all six rounds.
   SSR was more favorable. On a dedicated host compare all three modes
   using matched bodies and headers. Instrument listener lookup, application
   initialization, hooks and handler separately. For misses try skipping
   the empty page table, and decode only when a percent sign is present.
   Retain malformed-path handling. Check p95 and CPU per request.
2. **Measure first-use allocations.** The launcher parses the same
   configuration for TLS and shutdown. In compiled mode production prepare
   still imports the static plugin and constructs ignore patterns before
   selecting placeholder plugins. It creates a second manifest-derived
   path set. Try a single config parse with short-lived references and
   defer ordinary static setup to its actual consumers. Verify startup,
   retained heap, cache headers and plugin ordering. No savings measured yet.
3. **Profile the remaining warm build.** [Verified CRM reuse](RESULTS.md#local-aot-reuse-2026-12-30)
   took 9.59 s median on unchanged runs versus 69.83 s initial.
   [Reuse snapshots](https://github.com/absolutejs/absolutejs/blob/48b10d40d52be05b76b7c55adf522264f92dd7d4/src/cli/aotReuse.ts#L216-L295)
   traverse source and generated inputs and recheck them. Time asset build,
   capture, prerender, payload preparation, snapshot and output verification
   separately. Never substitute a timestamp for content verification or
   skip rechecking mutable inputs.
4. **Count bytes by consumer before reducing extraction.** [Native audit](RESULTS.md#linux-native-dependency-audit)
   found 82 files and 1.56 MiB in this AOT runtime tree versus 1,381 files
   and 35.46 MiB in JIT. These are logical file sizes. Track which paths
   need disk access rather than assuming an embedded asset is disposable.
   Distinguish client retention, extraction and Compute verification.
   [Archive batching](RESULTS.md#batched-archive-writes-2026-12-30) already
   improved fresh launch. Keep previous clients working during rollouts.
5. **Keep the directory scan change small.** The following experiment
   demonstrates a local cost only for wide trees. Its absolute impact is
   small next to the measured multi-second build.

## Directory traversal experiment

`collectFiles` at lines 121–138 repeatedly copies pending entries with
`concat`. The probe substitutes a loop appending children to that same
stack. It checks the complete ordered path list on every iteration.
Each of three independent Bun processes created 4,096 empty files per
layout, warmed four pairs, then alternated order for 16 measured pairs.
Times include directory enumeration and path construction. They exclude
file creation, hashing, compression, native compilation and assertions.

| Sibling directories | Files per directory | Original median ms across runs (range) | Append median ms across runs (range) | Faster pairs |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 512 | 1.15–1.33 | 1.18–1.38 | 21/48 |
| 128 | 32 | 1.44–1.66 | 1.42–1.62 | 21/48 |
| 2,048 | 2 | 19.59–22.41 | 11.21–12.09 | 48/48 |

For the widest layout the median paired reduction ranged from 40.3%
to 46.4% per run. Smaller layouts were mixed. No end-to-end build or
memory gain is established. Raw observations are in
[run 1](results/compiler-pipeline-1.json), [run 2](results/compiler-pipeline-2.json)
and [run 3](results/compiler-pipeline-3.json). Each pair lists original
then append regardless of execution order.

## Next compiler design

Start with one typed record per captured route. Include method, URL,
representation, origin module, static file if any, policy inputs, reason
for runtime dispatch and ordered hook references. Keep identifiers relative
to the build. Separate stable build facts from launch state such as secrets,
listening sockets, live database connections and worker handles. Preserve
literal lazy imports and reject unresolved AOT module references with
source locations. Extend the inventory to assets, plugins, server functions,
SSR, WebSockets and native dependencies after the route decision is proven.
Compare repeated builds for stable ordering and graph content while allowing
per-build extraction identifiers to vary.

## Reproduction

Point `framework` at a trusted checkout of the linked framework revision.
Use the Linux x64 trimmable candidate with SHA-256
`3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436`.
Run from this directory with that Bun first on PATH.

```bash
for i in 1 2 3; do
    bun compiler-pipeline.js "$framework" > "/tmp/compiler-pipeline-$i.json"
done
```

The probe checks the source hash before evaluating two template sections
and the scanner in memory. It uses synthetic files, opens no sockets and
expects the two historical dispatch mismatches. It does not launch a
compiled binary, measure RSS or test Windows.

## Compiled page dispatch on Linux

2026-12-30 · [Framework 541e5c1e](https://github.com/absolutejs/absolutejs/commit/541e5c1e56a7eddc1d90e2889b05e74bd49d5cb6) · [Test counts and package pins](results/compiled-page-dispatch.json)

A copied JIT binary from the parent package returned the captured HTML
for both a form POST and a route-data GET. The expected responses were
JSON reflecting a single increment. In the fixed package the production
application owns page responses. The listener keeps the public asset path.
The application uses the live server for guard checks and partial renders
even when the compiled launcher owns the socket.

Two Bun 1.4.2 builds of the framework matched byte for byte. The signed
package receipt covers the framework archive. The executable tests used
that archive's dist files and the local trimmable Linux x64 Bun
1.5.0+absolute.1 under a 4 GiB scope. The observations below concern
separate local fixture executables. No fixture binaries were uploaded.

| Fixture | Copied JIT | Copied standalone AOT | Copied shared AOT |
| --- | --- | --- | --- |
| Default locale, five captures | Pass | Pass | Pass |
| Negotiated English and French, ten captures | Pass | Pass | Pass |

The [integration test](https://github.com/absolutejs/absolutejs/blob/541e5c1e56a7eddc1d90e2889b05e74bd49d5cb6/tests/integration/cli/compiled-pages.test.ts)
made 54 assertions in JIT and 100 across the AOT pair, including build
checks. No Elysia route drift warnings appeared. Each run started a
copied output in a separate directory. Both configurations checked HEAD,
POST, web and mobile data, and the stored document. The localized case
checked the response language, Vary and internal copy handling. The
other case checked browser submission with JavaScript disabled, form
state, exact query capture, ETags, guard redirects and private caching,
per-request streamed slots, dynamic HTML, sidecar privacy and both
on-demand and timed refresh. The timer test aged the stored timestamp.
The shared test launched with the matching runtime directly.

Reproduce from the framework checkout with the pinned dist installed,
frozen dependencies, the package self-link and Chromium available.

```sh
bun test ./tests/integration/cli/compiled-pages.test.ts
ABSOLUTE_TEST_AOT=1 bun test ./tests/integration/cli/compiled-pages.test.ts
bun test ./tests/integration/compile.test.ts -t 'serves prerendered pages|serves route scale|runs after the source fixture is removed'
```

The additional stress cases cover browser assets, source removal and
route scale. The pageless JIT suite skipped its AOT-only case. The
server suites exercise ordinary production behavior separately.
The first page request now initializes the application. Measure that
cost separately from first asset and warm page responses before making
performance claims. Windows and PAAS remain outside this run.

The full framework unit suite ran on Bun 1.4.4 in a 4 GiB scope.
Automatic worker selection yielded 4,728 passes, four skips and one
failure. The Vue type cache worker test observed no background jobs.
It passed in isolation. With `ABSOLUTE_BUILD_WORKERS=2`, the full rerun
passed 4,729 tests with four skips. The cause of the intermittent
worker behavior remains unconfirmed. Framework typecheck, formatting
of the changed TypeScript files and client bundle isolation passed.
Lint reported eight existing warnings and no errors on those files.
