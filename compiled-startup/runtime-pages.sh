#!/usr/bin/env bash
# Verify the actual packaged Angular handler, using a TypeScript page outside the build.
set -euo pipefail
root=$PWD
test -f dist/angular/server.js
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
ln -s "$root/node_modules" "$work/node_modules"
cd "$work"
cat >Counter.ts <<'TS'
import { Component } from '@angular/core';
@Component({selector:'abs-example',standalone:true,template:'<p>raw-page-{{count}}</p>'})
export class Counter { count=42; }
export default Counter;
TS
cat >check.ts <<'TS'
import {handleAngularPageRequest} from '@absolutejs/absolute/angular/server';
const response = await handleAngularPageRequest({
    indexPath:'/counter.js', pagePath:import.meta.dir+'/Counter.ts'
});
const body = await response.text();
if (response.status !== 200 || !body.includes('raw-page-42')) {
    throw Error('Raw Angular page failed to render');
}
console.log('Packaged Angular raw TypeScript page passed');
TS
ABSOLUTE_ANGULAR_SSR_OUTDIR="$work/ssr" bun check.ts
