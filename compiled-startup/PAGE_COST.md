# Cost of production page dispatch on Linux x64

The [dispatch correction](COMPILER_PIPELINE.md#compiled-page-dispatch-on-linux) moves application startup to the first document. The old shortcut could answer a POST or a data request with stored HTML. Keep the correction. Optimize initialization and repeated dispatch independently.

## Results

WSL Linux x64, patched Bun 1.5.0+absolute.1, two CPUs worth of quota, 4 GiB memory limit. Compare [48b10d40](https://github.com/absolutejs/absolutejs/commit/48b10d40d52be05b76b7c55adf522264f92dd7d4) → [541e5c1e](https://github.com/absolutejs/absolutejs/commit/541e5c1e56a7eddc1d90e2889b05e74bd49d5cb6). Each cell shows the median of 12 processes per revision. The stylesheet column uses a separate set of launches with CSS requested first. Other columns use page-first launches.

| Output | First document ms | First stylesheet ms | Warm document µs | First API after pages ms | RSS after first document MiB | RSS after API MiB |
|---|---:|---:|---:|---:|---:|---:|
| JIT | 34.72 → 172.91 | 34.76 → 33.98 | 414 → 567 | 146.25 → 8.95 | 38.42 → 99.28 | 102.71 → 95.53 |
| Standalone AOT | 18.22 → 44.16 | 20.53 → 17.76 | 345 → 464 | 27.92 → 0.71 | 36.78 → 64.63 | 62.69 → 65.06 |
| Shared AOT | 20.54 → 46.78 | 19.55 → 19.08 | 396 → 500 | 27.36 → 0.70 | 38.03 → 64.29 | 64.34 → 64.74 |

All 36 page-first pairs had slower first documents and faster subsequent API requests. Median **paired** changes were +135.82 / −137.67 ms for JIT, +25.41 / −27.22 ms for standalone and +25.88 / −26.72 ms for shared. With CSS first, the next document still paid an extra 136.30, 27.58 and 26.49 ms respectively. No comparable startup penalty appeared on CSS. Avoid claiming a CSS speedup from these samples.

Warm page medians increased in 34 of 36 page-first pairs. Every final API response showed zero dynamic renders. Investigate handler work on a cache hit before changing dispatch. The first-page RSS gap largely disappears after the API. These snapshots include shared pages and exclude peak allocation.

## Protocol and reproduction

Use a clean temporary AbsoluteJS checkout at 541e5c1e with frozen dependencies, a self-link from node_modules/@absolutejs/absolute to the checkout, and the local patched Linux runtime first on PATH. Supply the two previously verified local package archives in revision order. The build script checks exact input hashes and expects a new output directory. Run from the framework checkout with BENCH pointing at this compiled-startup directory.

```sh
bash "$BENCH/page-cost.sh" "$OUT" "$OLD_ARCHIVE" "$FIXED_ARCHIVE"
python3 -B "$BENCH/page_cost.py" "$OUT" > "$OUT/run.json"
python3 -B "$BENCH/page_cost_stats.py" "$OUT/run.json"
```

One build per revision and format. The [observations](results/page-cost.json) include executable hashes. The runner checks both AOT files and runtime against the generated manifests. The JIT hash records identity only. Measurements are unsigned. Shared timing starts at direct runtime invocation and excludes deployment verification and launcher overhead.

Each of 12 rounds shuffles six format/order combinations and alternates revision order within each pair. Each process starts in an empty directory with fresh HOME and TMPDIR. First latency runs from before spawn through the full response including loopback connect retries at 0.5 ms intervals. Then request the other resource, five warmup documents, 40 timed documents and one state API on a reusable connection. Warm results summarize per-process medians. All 144 launches and 6,912 status, MIME and body checks passed.

This tiny captured page has no hydration or real workload. OS caches remain populated, including by hashing. Treat results as process startup and sequential client-observed latency on one host. Repeat with representative sites before projecting production savings. See the [application graph design](APPLICATION_GRAPH.md).
