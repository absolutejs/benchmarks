#!/usr/bin/env bash
# Use a fresh scratch directory and a verified local package.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
archive=$(realpath "$1")
mkdir fixture output
openssl genpkey -algorithm ED25519 -out local.pem
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
export PAGE_DATA="$PWD/content.txt"
printf first >content.txt
cd fixture
echo '{"name":"native-reuse","private":true,"type":"module"}' >package.json
bun add --ignore-scripts "$archive" elysia@2.0.0-rc.1 @absolutejs/compute@0.13.1
cat >absolute.config.ts <<'TS'
import {defineConfig} from '@absolutejs/absolute';
export default defineConfig({buildDirectory:'./dist', static:{routes:['/','/docs/detail']}});
TS
cat >server.ts <<'TS'
import { Elysia } from 'elysia';
import { networking, prepare } from '@absolutejs/absolute';
import { bindTask, createPool } from '@absolutejs/compute';
import square from './square';
const task = bindTask(createPool({maxWorkers:1}), square);
const { absolutejs } = await prepare();
async function page(name: string) {
    const content = process.env.PAGE_DATA ? await Bun.file(process.env.PAGE_DATA).text() : 'runtime';
    return new Response('<html><body>'+name+' '+content+'</body></html>',{headers:{'content-type':'text/html'}});
}
export const server = new Elysia().use(absolutejs)
    .get('/',()=>page('home'))
    .get('/docs/detail',()=>page('nested'))
    .get('/api/native',()=>task.run(7))
    .use(networking);
TS
cat >square.ts <<'TS'
import {dlopen} from 'bun:ffi';
import {defineTask} from '@absolutejs/compute';
import {isMainThread} from 'node:worker_threads';
export default defineTask(import.meta.url,(n:number)=>{
    if (isMainThread) throw Error('expected a worker');
    const lib=dlopen(import.meta.dir+'/square.native/square.so',{square:{args:['i32'],returns:'i32'}});
    try {return {answer:lib.symbols.square(n)};} finally {lib.close();}
});
TS
mkdir square.native
compile_multiplier() {
    printf 'int multiply(int a,int b){return a*b+%d;}' "$1" |
        cc -x c -shared -fPIC - -o square.native/libmultiply.so.1
}
compile_multiplier 0
echo 'extern int multiply(int,int); int square(int n){return multiply(n,n);}' |
    cc -x c -shared -fPIC - -Lsquare.native -l:libmultiply.so.1 '-Wl,-rpath,$ORIGIN' -o square.native/square.so
for run in initial repeat native page; do
    echo "$run"
    if [[ $run == native ]]; then compile_multiplier 1; fi
    if [[ $run == page ]]; then printf updated >"$PAGE_DATA"; fi
    /usr/bin/time -f '%e %M' -o "../$run.cost" bun node_modules/@absolutejs/absolute/dist/cli/index.js compile server.ts --config absolute.config.ts --outdir dist --outfile ../output/aot --aot --aot-reuse-key ../local.pem >"../$run.log" 2>&1
    test -s dist/_prerendered/index.html
    test -s dist/_prerendered/docs/detail.html
    test -s ../output/aot.aot.receipt.sig
    sha256sum ../output/{aot,aot.aot,aot.aot.json,aot.aot.receipt.sig} >"../$run.sha"
    if [[ $run == repeat ]]; then
        grep -q 'Reusing verified AOT pair' ../repeat.log
        cmp ../initial.sha ../repeat.sha
    elif grep -q 'Reusing verified AOT pair' "../$run.log"; then
        exit 1
    fi
    cd ..
    mv fixture hidden
    python3 -B "$bench/native_reuse.py" "$run"
    mv hidden fixture
    cd fixture
done
