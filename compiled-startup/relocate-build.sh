#!/usr/bin/env bash
# Run in a disposable framework checkout with the signed dist extracted.
set -euo pipefail
root=$PWD
out=$(realpath -m "$1")
mkdir -m 700 "$out"
mkdir -p "$out/src/html/pages"
cd "$out/src"
ln -s "$root/node_modules" node_modules
echo '{"private":true,"type":"module"}' >package.json
echo '<html><body>fixture</body></html>' >html/pages/Home.html
mkdir public; echo 'body{color:teal}' > public/style.css
cat >absolute.config.ts <<'TS'
import {defineConfig} from '@absolutejs/absolute';
export default defineConfig({
  publicDirectory:'./public',buildDirectory:'./build', htmlDirectory:'./html',
  shutdown:{readinessGraceMs:350,drainTimeoutMs:2000,cleanupTimeoutMs:500}
});
TS
echo "export const message = 'bundled';" >lazy.ts
cat >server.ts <<'TS'
import {Elysia} from 'elysia';
import {prepare,networking} from '@absolutejs/absolute';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
console.log('INIT_BEGIN');
const base = process.env.ABSOLUTE_LAUNCH_DIR ?? process.cwd();
const settings = process.env.TEST_SETTINGS;
const config = settings ? await Bun.file(resolve(base, settings)).json() : {label:'default'};
if (typeof config.label !== 'string') throw new Error('PRIVATE_INVALID_SETTINGS');
const {absolutejs}=await prepare();
export const server=new Elysia().use(absolutejs)
  .get('/label',()=>process.env.TEST_OVERRIDE ?? config.label)
  .get('/lazy',async ()=>(await import('./lazy')).message)
  .get('/plugin',async ()=>{
    const name=process.env.TEST_PLUGIN;
    if(!name) return 'disabled';
    return (await import(pathToFileURL(resolve(base, name)).href)).default(config.label);
  })
  .use(networking);
TS
export TEST_OVERRIDE=build-only TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for mode in jit aot; do
    bun "$root/dist/cli/index.js" compile server.ts --"$mode" --outdir build --outfile "../$mode" >"../$mode.log" 2>&1
done
sed -i '/export default defineConfig({/a\  compile:{aotAllowCodeFromDisk:true},' absolute.config.ts
bun "$root/dist/cli/index.js" compile server.ts --aot --outdir build --outfile ../disk >../disk.log 2>&1
grep -q 'AOT disk code enabled' ../disk.log
cd ..
sha256sum aot.aot.json disk.aot.json >pins
mv src retired
