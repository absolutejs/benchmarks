#!/usr/bin/env bash
# Run after paas-build.sh in its private working directory.
set -euo pipefail
umask 077
bench=$(dirname "$(realpath "$0")")
test "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" = unix:///var/run/docker.sock
export DOCKER_HOST=unix:///var/run/docker.sock
unset DOCKER_CONTEXT
test "$(docker image inspect ubuntu:24.04 --format '{{.Id}}')" = sha256:d9b8c34d61a9b9a3c44cab883d7d2f2619d674966ab520186f799cf32e3e0377
echo "3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $(command -v bun)" | sha256sum -c -
for color in blue green; do
    for mode in standalone shared; do
        ctx="$color/context-$mode"
        mkdir "$ctx"
        cp "$bench/Dockerfile.aot-local" "$ctx/Dockerfile"
        if [[ $mode == shared ]]; then
            mkdir "$ctx/cli"
            cp "$color"/crm/node_modules/@absolutejs/absolute/dist/cli/*.js "$ctx/cli/"
            chmod 755 "$ctx/cli"
            chmod 444 "$ctx/cli/"*.js
            cp "$(command -v bun)" "$ctx/bun"
            cp "$color/release/site.aot" "$color/release/site.aot.json" "$ctx/"
        else
            cp "$color/release/site" "$ctx/"
        fi
        docker buildx build --builder default --load --pull=false --network=none --platform linux/amd64 \
            --provenance=false --target "$mode" --iidfile "$color/$mode.id" "$ctx" >"$color/$mode.log" 2>&1 ||
            { tail -12 "$color/$mode.log"; exit 1; }
        echo "$color $mode $(cat "$color/$mode.id")"
    done
done
