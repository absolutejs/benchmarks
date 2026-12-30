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
cat >fault.ts <<'TS'
export async function failInsideRequest() {
  await Promise.resolve();
  throw new Error('PRIVATE_TEST_EXCEPTION');
}
TS
cat >server.ts <<'TS'
import {Elysia} from 'elysia';
import {prepare,networking} from '@absolutejs/absolute';
import {failInsideRequest} from './fault';
const {absolutejs}=await prepare();
export const server=new Elysia().use(absolutejs)
  .get('/ok',()=> 'ok')
  .get('/error',async ()=>{
    try {await failInsideRequest()}
    catch(error){console.error('TRACE',error.stack);throw error}
  })
  .get('/slow',async ()=>{
    console.log('REQUEST_STARTED');
    await Bun.sleep(process.env.LONG_REQUEST ? 10000 : 800);
    return 'finished';
  })
  .onStop(async ()=>{await Bun.sleep(30);console.log('CLEANUP_DONE')})
  .use(networking);
TS
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for mode in jit aot; do
    bun "$root/dist/cli/index.js" compile server.ts --"$mode" --outdir build --outfile "../$mode" >"../$mode.log" 2>&1
done
