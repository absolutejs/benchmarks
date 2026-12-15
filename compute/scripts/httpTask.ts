import { defineTask } from "@absolutejs/compute";
import task from "./task";
import { dashboardFrame } from "./frame";

let cached: Uint8Array | undefined;
type Input = { mode: "ts" | "rust"; data?: Uint8Array };
// Always recompute the answer. Only the decoded input can be worker-local.
export default defineTask(import.meta.url, ({ mode, data }: Input) =>
  task.execute({ mode, data: data ?? (cached ??= dashboardFrame()) }),
);
