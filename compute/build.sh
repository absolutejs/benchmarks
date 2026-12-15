#!/usr/bin/env bash
set -euo pipefail
: "${KERNEL_DIR:?Use a temporary build directory}"
mkdir -p "$KERNEL_DIR"
rustc -O --crate-type cdylib kernel.rs -o "$KERNEL_DIR/rust.so"
rustc -O --crate-type cdylib --target wasm32-unknown-unknown kernel.rs -o "$KERNEL_DIR/kernel.wasm"
GOMAXPROCS=2 CGO_ENABLED=1 go build -p 1 -buildmode=c-shared -o "$KERNEL_DIR/go.so" kernel.go
gcc -O2 -Wall -Wextra -Werror -shared -fPIC -I node_modules/node-api-headers/include \
  addon.c -L "$KERNEL_DIR" -l:rust.so -Wl,-rpath,'$ORIGIN' -o "$KERNEL_DIR/edges.node"
