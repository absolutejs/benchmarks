#!/usr/bin/env bash
# Run with a disposable self-linked checkout, after installing the signed dist.
set -eu
out=$(realpath "${1:?fresh directory for private logs}")
mkdir -p "$out"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for name in hmr/frameworks/{react,vue,svelte,angular,html,htmx}-hmr \
    hmr/multiframework/simultaneous-change hmr/lifecycle/island-hmr-browser \
    ssr/pages ssr/island-navigation-matrix-browser ssr/static-page-island-navigation-browser \
    ssr/angular-event-replay-browser ssr/angular-localize-browser \
    build/cross-framework-navigation-browser build/svelte-vue-navigation-browser \
    build/static-page-navigation-browser build/svelte-await-slot-hydration-browser \
    build/vue-routed-page-ssr-browser compile; do
    log="$out/${name//\//_}.log"
    echo "Running $name"
    status=0
    timeout -k 15s 900s bun test "./tests/integration/$name.test.ts" >"$log" 2>&1 || status=$?
    echo "$name $status $(grep -E '^ +[0-9]+ (fail|pass|skip)$' "$log"|xargs)" |tee -a "$out/results"
done
awk '$2 != 0 || !/ 0 fail$/{bad=1} END{exit bad}' "$out/results"
