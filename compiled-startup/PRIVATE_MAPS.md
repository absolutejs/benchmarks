# Private dependency maps in a standalone JIT build

**Keep this opt-in.** Removing 6,491 dependency source maps reduced the Linux CRM executable by 17.55 MiB and saved a median 437 ms on the first eight requests with an empty runtime directory. The same change lost live TypeScript locations for a map-aware consumer. The private archive recovered the exact location offline. No framework default changed.

## Performance

Medians of eight rounds on WSL Linux x64. Paired changes compare the private build with the full build within each round, so they can differ from subtraction of the displayed medians. Client time runs from the first HTTP request on established connections to the last complete body. Peak is per-server wait4 maximum RSS through shutdown.

| Measurement | Full | Private | Paired change | Private lower |
|---|---:|---:|---:|---:|
| Fresh first wave, ms | 2,148.72 | 1,727.12 | −437.36 | 7/8 |
| Extraction, ms | 1,501.77 | 1,138.95 | −403.52 | 8/8 |
| Gunzip within extraction, ms | 200.27 | 115.00 | −87.52 | 8/8 |
| Fresh peak, MiB | 266.37 | 228.55 | −36.71 | 8/8 |
| Restart first wave, ms | 543.88 | 549.30 | +7.84 | 3/8 |
| Restart peak, MiB | 187.79 | 201.09 | +11.57 | 3/8 |

The benefit concentrated in fresh extraction. No consistent restart improvement appeared. Restart memory warrants further measurement. The executable went from 226,654,648 to 208,251,320 bytes. The separate ZIP used 16,329,856 bytes. Keeping both files saves much less total storage than the executable reduction.

Use the [initialization profile](CRM_INIT.md) fixture, clocks, hardware limits and phase definitions. Both JIT variants use the same instrumented CRM and CLI. The private build filters only node_modules files ending in .map with JSON version 3, a sources array and a mappings string before payload packing. This recognizes ordinary maps without proving every one is safe to remove. Indexed maps without mappings, non-map assets and application maps stay in scope for normal packaging. This does not strip inline source maps or establish source secrecy.

The [timing runs](results/private-maps.json) alternate variant order and rotate the eight mixed routes. Each variant gets a fresh directory and a second process reusing that directory. All 256 responses passed across 32 launches. Separate untimed checks copied each executable alone into a fresh directory, loaded the HTMX page, posted a synthetic lead to the local stub and read it back.

## Diagnostics

The [integrity run](results/map-checks.json) compared both build trees and the full runtime. Every dependency path and SHA-256 matched. The private runtime had 22,063 retained files. Adding the 6,491 archived files (64,662,821 bytes) restored the exact 28,554-file set, with no overlap. The ZIP includes a per-map digest manifest and the private executable SHA-256. Verification requires the independently recorded ZIP digest. These are unsigned benchmark artifacts. The earlier framework package signature covers the input package only.

A diagnostic-only switch in both executables reads RxJS package metadata and triggers a TypeError inside its real CommonJS arrRemove function. The [map-aware control](results/map-compat.json) uses Node 26.14.0 with --enable-source-maps on the same extracted dependency. It does not run the CRM under Node.

| Consumer | Full | Private | Restored |
|---|---|---|---|
| Patched Bun 1.5.0+absolute.1 JIT | arrRemove.js:6:25 | arrRemove.js:6:25 | arrRemove.js:6:25 |
| Node with maps enabled | arrRemove.ts:8:23 | arrRemove.js:6:25 | arrRemove.ts:8:23 |

Node's SourceMap API applied the archived map to the generated frame offline and returned arrRemove.ts:8:23. A location does not guarantee source text is available. This test covers one dependency and one frame. Libraries can also read their own maps at runtime. Preserve existing packaging until a release implementation supports explicit selection, signed binary and diagnostic binding, private retrieval, and tests for missing maps, stack consumers and package-relative assets across platforms.

## Reproduce

Use the [same Linux setup](FIRST_BURST.md#reproduce), Node 26 and the pinned local archive and runtime. Run in compiled-startup under the same 4 GiB and two-CPU scope. Keep the work directory private. Supply fresh output paths for the archive. Only the aggregate measurements belong in the repository.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/dcb9cebaa4ce10b13b623cb2500b37f8153d0112/*.tgz)
(cd "$work" && bash "$bench/private-maps.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B private_maps.py "$work" >"$work/results.json"
python3 -B map_archive.py "$work" "$work/diagnostics" >"$work/checks.json"
python3 -B map_compat.py "$work" "$work/checks.json" >"$work/compat.json"
python3 -B private_maps_stats.py "$work/results.json"
python3 -B -m unittest
```
