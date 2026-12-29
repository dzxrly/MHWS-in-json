import { onMounted, onServerPrefetch, shallowRef } from "vue";
import { getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { dataPath, type Locale } from "../../i18n";
import type { Mission } from "./catalog";

export interface HitzoneRow {
  part: string;
  state: string;
  kind: "part" | "break" | "state" | "scar" | "weak";
  values: number[];
  baseline?: number[];
}

interface HitzoneCatalog {
  profiles: Record<string, { note?: string; rows: HitzoneRow[] }>;
}

interface HitzoneText {
  parts: Record<string, string>;
  states: Record<string, string>;
  notes: Record<string, string>;
}

export interface MissionHitzoneData extends HitzoneCatalog {
  text: HitzoneText;
}

// MissionDetails is keyed by quest ID. Keep the embedded slice separate from loadJson's full files.
export function useMissionHitzones(quest: Mission, locale: Locale) {
  const ssr = useSsrDataContext();
  const key = dataPath(locale, `missions/hitzones/${quest.id}`);
  const data = shallowRef(getPreloadedSlice<MissionHitzoneData>(key, ssr));
  const error = shallowRef<Error | null>(null);
  const ids = new Set<string>();
  for (const monster of [...quest.targets, ...(quest.subBosses ?? [])]) {
    if (monster.hitzoneId) ids.add(monster.hitzoneId);
  }

  async function load() {
    const [catalog, text] = await Promise.all([
      loadJson<HitzoneCatalog>("missions/hitzones.json", ssr),
      loadJson<HitzoneText>(dataPath(locale, "missions/hitzone_text.json"), ssr),
    ]);
    const slice: MissionHitzoneData = { profiles: {}, text: { parts: {}, states: {}, notes: {} } };
    for (const id of ids) {
      const profile = catalog.profiles[id];
      if (!profile?.rows.length) throw new Error(`missions/hitzones.json · ${id}`);
      slice.profiles[id] = profile;
      if (profile.note) slice.text.notes[profile.note] = text.notes[profile.note];
      for (const { part, state } of profile.rows) {
        slice.text.parts[part] = text.parts[part];
        slice.text.states[state] = text.states[state];
      }
    }
    data.value = slice;
    if (ssr) setPreloadedSlice(key, slice, ssr);
  }

  if (ids.size) {
    onServerPrefetch(load);
    onMounted(async () => {
      if (data.value) return;
      try {
        await load();
      } catch (failure) {
        error.value = failure instanceof Error ? failure : new Error(String(failure));
      }
    });
  }
  return { data, error };
}
