import type { SearchEvent } from "../types.ts";
import { search, type Job } from "./search.ts";

self.onmessage = ({ data }: MessageEvent<Job>) => {
  search(data, (event: SearchEvent) => self.postMessage(event)).catch(error => {
    self.postMessage({ type: "error", message: String(error) });
  });
};
