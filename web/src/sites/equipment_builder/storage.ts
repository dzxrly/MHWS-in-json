import { ref, watch } from "vue";
import { interpolate } from "../../i18n";
import type { Catalog } from "./catalog";
import { initialProfile, readProfile, type Profile } from "./profile";

const key = "mhws.equipment_builder";

export function useProfile(cat: Catalog) {
  const { c, data } = cat;
  const profile = ref(initialProfile(cat));
  const notice = ref("");
  const preserved = ref("");
  const versionText = (p: Profile) => p.gameVersion === data.gameVersion ? "" :
    interpolate(c.version, { old: p.gameVersion, current: data.gameVersion });
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(key);
    if (raw !== null) {
      const saved = readProfile(cat, raw);
      if (versionText(saved)) {
        preserved.value = raw;
        notice.value = versionText(saved);
      } else profile.value = saved;
    }
  } catch {
    if (raw !== null) preserved.value = raw;
    notice.value = raw === null ? c.storage : c.invalid;
  }

  watch(profile, value => {
    if (preserved.value) return;
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      notice.value = c.storage;
    }
  }, { deep: true });

  function download(content: string) {
    const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "mhws-equipment.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function restore(text: string) {
    try {
      const next = readProfile(cat, text);
      if (!confirm([versionText(next), c.overwrite].filter(Boolean).join("\n"))) return false;
      preserved.value = "";
      notice.value = "";
      next.gameVersion = data.gameVersion;
      profile.value = next;
      return true;
    } catch {
      notice.value = c.invalid;
      return false;
    }
  }

  function discard() {
    if (!confirm(c.overwrite)) return;
    preserved.value = "";
    notice.value = "";
    profile.value = { ...profile.value };
  }

  return { profile, notice, preserved, download, restore, discard };
}
