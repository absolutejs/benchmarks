import { defineTask } from "@absolutejs/compute";
import { dlopen, ptr } from "bun:ffi";
export const width = 1920,
  size = width * 1080;
export type Mode = "ts" | "rust" | "wasm" | "go" | "napi";
const dir = process.env.KERNEL_DIR;
const native = (mode: "go" | "rust") =>
  dlopen(`${dir}/${mode}.so`, {
    edges: { args: ["ptr", "u32"], returns: "u32" },
  });
const libs: Partial<Record<"go" | "rust", ReturnType<typeof native>>> = {};
let addon: { edges(data: Uint8Array): number } | undefined;
let wasm: WebAssembly.Instance | undefined;

export function reference(data: Uint8Array) {
  let n = 0;
  for (let y = 1; y < 1079; y++)
    for (let x = 1; x < width - 1; x++) {
      const i = y * width + x;
      const lap =
        4 * data[i]! -
        data[i - 1]! -
        data[i + 1]! -
        data[i - width]! -
        data[i + width]!;
      n += Number(Math.abs(lap) > 128);
    }
  return n;
}

export default defineTask(
  import.meta.url,
  async ({ mode, data }: { mode: Mode; data: Uint8Array }) => {
    if (!(data instanceof Uint8Array) || data.byteLength !== size)
      throw new RangeError("Expected one 1080p grayscale frame");
    if (mode === "ts") return reference(data);
    if (mode === "napi") {
      addon ??= require(`${dir}/edges.node`) as NonNullable<typeof addon>;
      return addon.edges(data);
    }
    if (mode === "wasm") {
      wasm ??= new WebAssembly.Instance(
        new WebAssembly.Module(
          await Bun.file(`${dir}/kernel.wasm`).arrayBuffer(),
        ),
      );
      const { memory, FRAME, edges } = wasm.exports as {
        memory: WebAssembly.Memory;
        FRAME: WebAssembly.Global;
        edges: (p: number, len: number) => number;
      };
      new Uint8Array(memory.buffer, FRAME.value, size).set(data);
      return edges(FRAME.value, size);
    }
    if (mode !== "go" && mode !== "rust") throw new Error("Unknown mode");
    const lib = (libs[mode] ??= native(mode));
    return lib.symbols.edges(ptr(data), size);
  },
);
