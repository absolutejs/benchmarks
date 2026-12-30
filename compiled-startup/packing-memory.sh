#!/usr/bin/env bash
# Run with the two compiler commits available locally and dependencies installed.
set -euo pipefail
framework=$(realpath "${1:?framework checkout}")
build=$(realpath "${2:?mixed site build directory}")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
ln -s "$framework/node_modules" "$work/node_modules"
for version in before after;do
    case $version in
        before) rev=7ec75915c5a45b06cc54c9522f590040e4bd5ca6 ;;
        after) rev=26dc1059362dd4fa580209221547593a10c9a659 ;;
    esac
    mkdir "$work/$version"
    for file in buildPerformance.ts embeddedFilePlan.ts;do
        git -C "$framework" show "$rev:src/build/$file" >"$work/$version/$file"
    done
done
cat >"$work/sample.ts" <<'TS'
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
const [, , version, root] = process.argv;
const lib = await import('./'+version+'/embeddedFilePlan.ts');
const paths = readdirSync(join(root,'node_modules'),{recursive:true,withFileTypes:true})
    .filter(item => item.isFile()).map(item => join(item.parentPath,item.name)).sort();
if (!paths.length) throw Error('Missing dependencies');
const plan = lib.planEmbeddedFiles(root,paths);
await lib.withEmbeddedPayloadDirectory(async directory => {
    const start = performance.now();
    const result = await lib.prepareEmbeddedPayloads(plan,[],directory,true);
    const elapsed = performance.now() - start;
    const peak = process.resourceUsage().maxRSS;
    const hash = createHash('sha256');
    for (const block of result.blocks) {
        hash.update(JSON.stringify(block.members));
        hash.update(readFileSync(block.path));
    }
    console.log(version, paths.length, result.packed.size, elapsed.toFixed(2), peak, hash.digest('hex'));
});
TS
for version in before after after before before after after before;do
    bun "$work/sample.ts" "$version" "$build"
done
