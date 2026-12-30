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
echo '<!doctype html><html><body>fallback-error {{ message }}</body></html>' >html/pages/error.html
mkdir public; echo 'body{color:teal}' > public/style.css
cat >absolute.config.ts <<'TS'
import {defineConfig} from '@absolutejs/absolute';
export default defineConfig({
  publicDirectory:'./public',buildDirectory:'./build', logging:{requests:"json",requestIdHeader:"x-edge-id"},reactDirectory:"./react",htmlDirectory:'./html',
  shutdown:{readinessGraceMs:350,drainTimeoutMs:2000,cleanupTimeoutMs:500}
});
TS
mkdir -p react/pages
cat >react/pages/probe.tsx <<'TS'
import React from 'react';
let ready=false;
let wait:Promise<void>|undefined;
function BoundaryFailure({late}:{late:boolean}){
  if(late&&!ready) throw (wait??=new Promise<void>(done=>setTimeout(()=>{ready=true;done()},120)));
  throw new Error('PRIVATE_BOUNDARY');
}
export function ProbePage({name}:{name:string}){
  const fail=name==='fail';
  if(name==='late'||name==='early')return <html><body><React.Suspense fallback={<div>partial</div>}>
    <BoundaryFailure late={name==='late'}/>
  </React.Suspense></body></html>;
  if(fail)throw new Error('PRIVATE_RENDER');
  return <html><body>render-ok</body></html>;
}
TS
cat >server.ts <<'TS'
import {AsyncLocalStorage} from 'node:async_hooks';
import {Elysia} from 'elysia';
import {asset,getCurrentRequestId,prepare,networking,registerTracer,onServerError} from '@absolutejs/absolute';
import {handleReactPageRequest} from '@absolutejs/absolute/react';
import {ProbePage} from './react/pages/probe';
const context=new AsyncLocalStorage<string>();
const emit=(event:string,data={})=>console.log(JSON.stringify({event,current:getCurrentRequestId(),trace:context.getStore(),...data}));
emit('init');
registerTracer({startActiveSpan(name,options,run){
  const trace=context.getStore();
  let exceptions=0,status=0;
  const span={
    addEvent(){return span},setAttribute(){return span},setAttributes(){return span},
    isRecording(){return true},recordException(){exceptions++},
    setStatus(value){status=value.code;return span},
    end(){emit('end',{name,original:trace,exceptions,status})}
  };
  emit('start',{name});
  return run(span);
}});
onServerError(({kind,framework,method,path,requestId})=>emit('report',{kind,framework,method,path,requestId}));
const {absolutejs,manifest}=await prepare();
const id=(request:Request)=>request.headers.get('x-edge-id') ?? 'none';
export const server=new Elysia().use(absolutejs)
  .onError(({request,error,set})=>{
    if(error.message!=='PRIVATE_CUSTOM')return;
    emit('custom',{edge:id(request),echo:set.headers['x-request-id']});
    set.status=422;
    return {error:'handled'};
  })
  .get('/custom',async ()=>{await Bun.sleep(10);throw new Error('PRIVATE_CUSTOM')})
  .get('/override',({set})=>{set.status=503;return new Response('retry')})
  .get('/status',()=>new Response('rejected',{status:409}))
  .get('/page/:name',({request,params})=>context.run(id(request),async ()=>{
    await Bun.sleep(params.name==='fail'?10:25);
    return handleReactPageRequest({Page:ProbePage,index:asset(manifest,'ProbeIndex'),props:{name:params.name}});
  }))
  .get('/slow',({request})=>context.run(id(request),async ()=>{
    emit('slow-start');
    await Bun.sleep(750);
    emit('slow-finish');
    return 'finished';
  }))
  .onStop(()=>{emit('cleanup')})
  .use(networking);
TS
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for mode in jit aot;do
    bun "$root/dist/cli/index.js" compile server.ts --"$mode" --outdir build --outfile "../$mode" >"../$mode.log" 2>&1
done
cd ..
sha256sum aot.aot.json >pin
mv src retired
