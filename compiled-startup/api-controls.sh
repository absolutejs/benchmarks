#!/usr/bin/env bash
# Run after api-build.sh in the same working directory.
set -euo pipefail
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir controls
mv template/node_modules controls/
cd controls
echo '{"private":true,"type":"module","name":"api-controls"}' >package.json
cat >absolute.config.ts <<'TS'
import {defineConfig} from '@absolutejs/absolute';
export default defineConfig({buildDirectory:'./dist'});
TS
cat >handler.ts <<'TS'
export const path = '/api/recent-contacts';
export async function contacts(request: Request) {
    const headers = {Vary:'HX-Request'};
    if (request.headers.get('hx-request') === 'true')
        return new Response('<p>No leads yet.</p>',{headers});
    return Response.json({contacts:[],cursorAt:Date.now()},{headers});
}
TS
cat >raw.ts <<'TS'
import {contacts,path} from './handler';
Bun.serve({port:Number(process.env.PORT), fetch(request){
    if(request.method === 'GET' && new URL(request.url).pathname === path) return contacts(request);
    return new Response(null,{status:404});
}});
TS
cat >routes.ts <<'TS'
import {Elysia} from 'elysia';
import {contacts,path} from './handler';
export const routes = new Elysia().get(path,({request})=>contacts(request));
TS
cat >elysia.ts <<'TS'
import {routes} from './routes';
routes.compile();
Bun.serve({port:Number(process.env.PORT),fetch:routes.fetch});
TS
cat >absolute.ts <<'TS'
import {Elysia} from 'elysia';
import {networking,prepare} from '@absolutejs/absolute';
import {routes} from './routes';
const {absolutejs} = await prepare();
const app = new Elysia();
const plugin = process.env.CRM_PROBE_PLUGIN !== 'off';
if (plugin) app.use(absolutejs);
app.get('/probe-mode',()=>plugin?'on':'off');
app.use(routes);
const server = networking(app);
export default server;
TS
for mode in jit aot; do
    flags=()
    if [[ $mode == aot ]]; then flags+=(--aot); fi
    for layer in raw elysia; do
        mkdir "../$layer-$mode"
        bun build --compile --production "${flags[@]}" "$layer.ts" --outfile "../$layer-$mode/site" >"../$layer-$mode.log" 2>&1
    done
    mkdir "../absolute-$mode"
    bun node_modules/@absolutejs/absolute/dist/cli/index.js compile absolute.ts --outdir dist --outfile "../absolute-$mode/site" --"$mode" >"../absolute-$mode.log" 2>&1
done
