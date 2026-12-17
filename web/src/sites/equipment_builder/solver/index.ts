import type { Build, Data, Query, SearchEvent } from "../types.ts";
import type { Job } from "./search.ts";

function workerCount(q: Query) {
  // A single GPU dispatch covers all branches. Small CPU requests are
  // frequently faster than the startup of a second worker.
  const free = 5 - Object.keys(q.locks).length;
  const filters = q.minResistance.filter(n => n > -999).length + Number(q.minDefense > 0);
  if (q.engine === "gpu" || free < 3 || q.targets.length + filters < 4) return 1;
  const threads = navigator.hardwareConcurrency || 2;
  const memory = (navigator as Navigator & { deviceMemory?: number }).deviceMemory;
  const small = memory != null && memory <= 4 || matchMedia("(pointer: coarse)").matches;
  return Math.max(1, Math.min(small ? 2 : 4, threads - 1));
}

export function startSearch(data: Data, query: Query, emit: (event: SearchEvent) => void): () => void {
  const workers: Worker[] = [];
  let stopped = false;
  const cancel = () => {
    stopped = true;
    for (const worker of workers) worker.terminate();
  };
  const fail = (message: string) => {
    if (stopped) return;
    cancel();
    emit({ type: "error", message });
  };

  try {
    const shards = workerCount(query);
    const counts = Array<number>(shards).fill(0);
    const checked = () => counts.reduce((sum, n) => sum + n, 0);
    const seen = new Set<string>();
    let active = shards;
    const searchingOwned = new Set<number>();
    const pending: Build[] = [];
    function report(batch: Build[]) {
      const builds: Build[] = [];
      for (const build of batch) {
        const key = build.armor.join("|");
        if (seen.has(key)) continue;
        seen.add(key);
        builds.push(build);
        if (seen.size >= query.limit) break;
      }
      if (builds.length) emit({ type: "results", builds });
      if (!stopped && seen.size >= query.limit) {
        cancel();
        emit({ type: "done", checked: checked(), limited: true });
      }
    }
    // Weapon catalog and creation pairs are already resolved by the UI.
    const input = { ...data, weapons: [], artian: [] };
    for (let shard = 0; shard < shards; shard++) {
      if (query.owned.length && (query.mode === "all" || query.mode === "owned")) searchingOwned.add(shard);
      const worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
      workers.push(worker);
      worker.onerror = e => fail(e.message);
      worker.onmessageerror = () => fail("Worker message could not be read");
      worker.onmessage = ({ data: event }: MessageEvent<SearchEvent>) => {
        if (stopped) return;
        if (event.type === "error") return fail(event.message);
        if (event.type === "progress") {
          counts[shard] = event.checked;
          emit({ ...event, checked: checked() });
          return;
        }
        if (event.type === "results") {
          if (!searchingOwned.size) return report(event.builds);
          const owned = event.builds.filter(b => b.source === "owned");
          if (owned.length) report(owned);
          if (owned.length === event.builds.length) return;
          pending.push(...event.builds.filter(b => b.source !== "owned"));
        } else {
          counts[shard] = event.checked;
          worker.terminate();
          active--;
        }
        searchingOwned.delete(shard);
        if (!stopped && !searchingOwned.size && pending.length) report(pending.splice(0));
        if (!stopped && !active) {
          cancel();
          emit({ type: "done", checked: checked(), limited: false });
        }
      };
      worker.postMessage({ data: input, query, shard, shards } satisfies Job);
    }
  } catch (error) {
    fail(String(error));
  }
  return cancel;
}
