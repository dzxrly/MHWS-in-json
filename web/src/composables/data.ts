import { inject, type InjectionKey } from "vue";

export type JsonLoader = <T>(path: string) => T;

export interface SsrDataContext {
  readJson: JsonLoader;
  preloaded: Record<string, unknown>;
}

export const SSR_DATA_KEY: InjectionKey<SsrDataContext> = Symbol("ssr-data");

const jsonCache = new Map<string, unknown>();
const inflight = new Map<string, Promise<unknown>>();
let clientPreload: Record<string, unknown> = {};

if (typeof window !== "undefined") {
  const embedded = (window as Window & { __PRELOADED_DATA__?: Record<string, unknown> }).__PRELOADED_DATA__;
  if (embedded && typeof embedded === "object") {
    clientPreload = embedded;
  }
}

export function getPreloadedSlice<T>(key: string, context?: SsrDataContext | null): T | undefined {
  if (context && key in context.preloaded) {
    return context.preloaded[key] as T;
  }
  if (key in clientPreload) {
    return clientPreload[key] as T;
  }
  return undefined;
}

export function setPreloadedSlice(key: string, value: unknown, context?: SsrDataContext | null) {
  if (context) {
    context.preloaded[key] = value;
  } else {
    clientPreload[key] = value;
  }
}

export function useSsrDataContext(): SsrDataContext | null {
  return inject(SSR_DATA_KEY, null);
}

export function getCachedJson<T>(path: string): T | undefined {
  return jsonCache.get(path) as T | undefined;
}

export async function loadJson<T>(path: string, context?: SsrDataContext | null): Promise<T> {
  if (context) {
    return context.readJson<T>(path);
  }
  if (jsonCache.has(path)) {
    return jsonCache.get(path) as T;
  }
  const existing = inflight.get(path);
  if (existing) {
    return existing as Promise<T>;
  }
  const promise = fetch(`${import.meta.env.BASE_URL}data/${path}`)
    .then(async (response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status} · ${path}`);
      const data = (await response.json()) as T;
      jsonCache.set(path, data);
      return data;
    })
    .finally(() => {
      inflight.delete(path);
    });
  inflight.set(path, promise);
  return promise;
}

// The data package's preview flag, shown on the home page.
export interface SiteInfo {
  schemaVersion: number;
  preview: boolean;
}
export function loadSiteInfo() {
  return loadJson<SiteInfo>("site.json");
}
