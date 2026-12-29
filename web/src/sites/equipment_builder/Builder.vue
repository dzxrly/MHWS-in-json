<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { GameIcon, Icon, SiteButton, SiteControlGroup, SiteSelect } from "../../components";
import { elements, plain, provideCatalog, weaponIcons } from "./catalog";
import { currentWeapon, initialProfile, makeQuery, type Favorite } from "./profile";
import { useProfile } from "./storage";
import { startSearch } from "./solver";
import type { Data, Labels, SearchEvent } from "./types";
import SkillPicker from "./SkillPicker.vue";
import CharmsPanel from "./CharmsPanel.vue";
import WeaponPanel from "./WeaponPanel.vue";
import FiltersPanel from "./FiltersPanel.vue";
import InventoryPanel from "./InventoryPanel.vue";
import BuildCard from "./BuildCard.vue";

const props = defineProps<{ data: Data; labels: Labels }>();
const cat = provideCatalog(props.data, props.labels);
const { c, name, level, slotsText, skillText } = cat;
const { profile, notice, preserved, restore, discard, download } = useProfile(cat);
const q = computed({ get: () => profile.value.conditions, set: v => profile.value.conditions = v });
const weapon = computed(() => currentWeapon(cat, q.value.weapon));
const charmSummary = computed(() => {
  const { mode, selected } = q.value;
  return mode === "owned" ? c.modes.owned + " · " + selected.length : c.modes[mode];
});
const file = ref<HTMLInputElement>();
const nav = ref<HTMLElement>();
const summary = ref<HTMLElement>();
const tabs = [
  ["skills", "skill"], ["weapon", "sword"], ["inventory", "jewel"], ["charms", "equipment"],
  ["filters", "tune"], ["results", "search"], ["favorites", "bookmark"],
] as const;
type Tab = typeof tabs[number][0];
const tab = ref<Tab>("skills");
const resetKey = ref(0);
const results = shallowRef<Favorite[]>([]);
const status = ref<"idle" | "running" | "done" | "limited" | "cancelled" | "noResults" | "failed">("idle");
const checked = ref(0);
const engine = ref("");
const fallback = ref(false);
const failure = ref("");
const sort = ref<"defaultSort" | "free" | "defense" | "ownership">("defaultSort");
const running = computed(() => status.value === "running");
const conditionsKey = computed(() => JSON.stringify(q.value));
let searchedConditions = "";
const invalid = computed(() => q.value.mode === "owned" && !q.value.selected.length);
const saved = computed(() => new Map(profile.value.favorites.map((item, i) => [identity(item), i])));
const sorted = computed(() => {
  const items = tab.value === "favorites" ? profile.value.favorites : results.value;
  const rank = { owned: 3, fixed: 2, none: 1, theory: 0 };
  if (sort.value === "defaultSort") return items;
  return items.slice().sort(({ build: a }, { build: b }) => {
    if (sort.value === "defense") return b.defense - a.defense;
    if (sort.value === "ownership") return rank[b.source] - rank[a.source];
    return b.free.length - a.free.length || b.free.reduce((n, s) => n + s.level, 0) - a.free.reduce((n, s) => n + s.level, 0);
  });
});

function identity(item: Favorite) {
  const { armor, charm, placements } = item.build;
  return JSON.stringify([item.weapon, item.upgrade, armor, charm, placements]);
}

function toggleFavorite(item: Favorite) {
  const index = saved.value.get(identity(item));
  if (index == null) profile.value.favorites.unshift(plain(item));
  else profile.value.favorites.splice(index, 1);
}

function go(key: Tab) {
  tab.value = key;
  nextTick(() => {
    if (nav.value && nav.value.getBoundingClientRect().top < 80) nav.value.scrollIntoView({ block: "start" });
  });
}

let stop: (() => void) | undefined;
let run = 0;
function cancel() {
  run++;
  stop?.();
  stop = undefined;
  if (running.value) status.value = "cancelled";
}
onBeforeUnmount(cancel);
watch(conditionsKey, key => {
  // A lock followed immediately by search already uses the new conditions.
  if (key === searchedConditions || status.value === "idle") return;
  cancel();
  status.value = "idle";
  results.value = [];
  engine.value = failure.value = "";
  checked.value = 0;
  fallback.value = false;
});

function search() {
  if (invalid.value) return go("charms");
  cancel();
  const current = run;
  searchedConditions = conditionsKey.value;
  const query = makeQuery(cat, q.value);
  const snapshot = plain({ weapon: q.value.weapon, targets: q.value.targets, upgrade: q.value.upgrade });
  results.value = [];
  status.value = "running";
  checked.value = 0;
  engine.value = "";
  fallback.value = false;
  failure.value = "";
  go("results");
  function receive(event: SearchEvent) {
    if (run !== current || !running.value) return;
    switch (event.type) {
      case "results":
        results.value = [...results.value, ...event.builds.map(build => ({ ...snapshot, build }))];
        break;
      case "progress":
        checked.value = event.checked;
        engine.value = c[event.engine];
        fallback.value ||= !!event.fallback;
        break;
      case "done":
        checked.value = event.checked;
        status.value = event.limited ? "limited" : results.value.length ? "done" : "noResults";
        break;
      case "error":
        failure.value = event.message;
        status.value = "failed";
    }
  }
  try {
    stop = startSearch(cat.data, query, receive);
  } catch (error) {
    receive({ type: "error", message: String(error) });
  }
}

function lockSearch(id: string) {
  q.value.locks[cat.armor.get(id)!.part] = id;
  q.value.excluded = q.value.excluded.filter(key => key !== id);
  search();
}

function reset() {
  const { inventory, owned, ownedFixed, selected, mineOnly } = q.value;
  q.value = { ...initialProfile(cat).conditions, inventory, owned, ownedFixed, selected, mineOnly };
  resetKey.value++;
  go("skills");
}

function importProfile(content: string) {
  if (restore(content)) {
    cancel();
    results.value = [];
    status.value = "idle";
    engine.value = failure.value = "";
    checked.value = 0;
    fallback.value = false;
    resetKey.value++;
    go("skills");
  }
}
async function readFile(input: HTMLInputElement) {
  const selectedFile = input.files?.[0];
  input.value = "";
  if (!selectedFile) return;
  try {
    importProfile(await selectedFile.text());
  } catch {
    notice.value = c.invalid;
  }
}
</script>

<template>
  <Teleport to="#equipment-backup">
    <input ref="file" hidden type="file" accept=".json,application/json" @change="readFile($event.target as HTMLInputElement)" />
    <SiteControlGroup layout="equal">
      <SiteButton variant="tonal" icon="upload" @click="file?.click()">{{ c.importData }}</SiteButton>
      <SiteButton variant="tonal" icon="download" @click="download(JSON.stringify(profile))">{{ c.exportData }}</SiteButton>
    </SiteControlGroup>
  </Teleport>
  <div v-if="notice" role="alert" class="eb-warning">
    <p>{{ notice }}</p>
    <div v-if="preserved" class="eb-row">
      <p>{{ c.preserved }}</p>
      <SiteButton variant="text" @click="download(preserved)">{{ c.backup }}</SiteButton>
      <SiteButton variant="text" @click="importProfile(preserved)">{{ c.restore }}</SiteButton>
      <SiteButton variant="text" @click="discard">{{ c.replace }}</SiteButton>
    </div>
  </div>
  <nav ref="nav" class="eb-tabs" :aria-label="c.title">
    <SiteButton v-for="[key, icon] in tabs" :key="key" variant="text" :icon="icon" :aria-pressed="tab === key" @click="go(key)">
      {{ c[key] }}
      <span v-if="key === 'results' && results.length">{{ results.length }}</span>
      <span v-if="key === 'favorites' && profile.favorites.length">{{ profile.favorites.length }}</span>
    </SiteButton>
  </nav>
  <div class="eb-layout">
    <section :key="resetKey" class="surface eb-panel eb-stack">
      <SkillPicker v-if="tab === 'skills'" v-model="q.targets" />
      <WeaponPanel v-if="tab === 'weapon'" v-model="q.weapon" />
      <InventoryPanel v-if="tab === 'inventory'" v-model="q" />
      <div v-show="tab === 'charms'" class="eb-stack"><CharmsPanel v-model="q" /></div>
      <FiltersPanel v-if="tab === 'filters'" v-model="q" />
      <template v-if="tab === 'results' || tab === 'favorites'">
        <SiteControlGroup>
          <h2 class="eb-grow">{{ c[tab] }} · {{ sorted.length }}</h2>
          <SiteSelect v-if="sorted.length" v-model="sort" :label="c.sort"
            :options="(['defaultSort','free','defense','ownership'] as const).map(value => ({ value, label: c[value] }))" />
        </SiteControlGroup>
        <div v-if="tab === 'results'" role="status" class="eb-stack">
          <div v-if="running" class="progress" />
          <p :class="{ 'eb-error': failure }">{{ c[status] }} {{ failure }}</p>
          <p v-if="checked || engine" class="eb-caption">{{ engine }} · {{ c.checked }} {{ checked.toLocaleString(cat.locale) }}</p>
          <p v-if="fallback" class="eb-warning">{{ c.fallback }}</p>
        </div>
        <p v-else-if="!sorted.length" class="eb-caption">{{ c.noFavorites }}</p>
        <BuildCard v-for="item in sorted" :key="identity(item)" :item="item"
          :saved="saved.has(identity(item))" @favorite="toggleFavorite(item)" @lock="lockSearch" />
      </template>
    </section>
    <aside ref="summary" class="surface eb-summary">
      <div class="eb-summary-content eb-stack">
        <div class="eb-row">
          <h2 class="eb-grow">{{ c.summary }}</h2>
          <SiteButton variant="text" @click="reset">{{ c.reset }}</SiteButton>
        </div>
        <button class="eb-weapon" @click="go('weapon')">
          <span class="eb-row">
            <GameIcon :name="weaponIcons[q.weapon.type]" />
            <span class="eb-grow">{{ labels.weaponTypes[q.weapon.type] }} · {{ name(weapon.id) }}</span>
            <Icon name="tune" />
          </span>
          <span class="eb-row">
            <span v-for="(s, i) in weapon.slots" :key="i" class="eb-slot"><Icon name="jewel" />{{ s.level }}</span>
            <span v-if="weapon.defense">{{ c.defense }} +{{ weapon.defense }}</span>
          </span>
          <span v-if="weapon.skills.length">{{ skillText(weapon.skills) }}</span>
        </button>
        <h3>{{ c.selectedSkills }} · {{ q.targets.length }}</h3>
        <p v-if="!q.targets.length" class="eb-caption">{{ c.hint }}</p>
        <div v-else class="eb-stack eb-targets">
          <SiteControlGroup v-for="(target, i) in q.targets" :key="target.id">
            <span class="eb-grow">{{ name(target.id) }}</span>
            <SiteSelect v-model="target.level" :label="name(target.id)"
              :options="cat.skills.get(target.id)!.levels.map(value => ({ value, label: level(target.id, value) }))" />
            <SiteButton variant="icon" icon="close" :aria-label="c.remove + ' ' + name(target.id)" @click="q.targets.splice(i, 1)" />
          </SiteControlGroup>
        </div>
        <div class="eb-stack eb-conditions">
          <button @click="go('charms')">{{ c.charms }} · {{ charmSummary }}</button>
          <button @click="go('inventory')">{{ c.inventory }} · {{ q.mineOnly ? c.mineOnly : Object.keys(q.inventory).length ? c.limitedStock : c.unlimited }}</button>
          <button @click="go('filters')">
            R{{ q.minRare }}–{{ q.maxRare }} · {{ q.upgrade ? c.upgrade : c.base }}
            <span v-if="q.minDefense"> · {{ c.defense }} ≥ {{ q.minDefense }}</span>
            <template v-for="([key, icon], i) in elements" :key="key">
              <span v-if="q.minResistance[i] !== -999" class="eb-resistance">
                · <GameIcon :name="icon" /> {{ c[key] }} ≥ {{ q.minResistance[i] }}
              </span>
            </template>
            <span v-if="q.reserve.length"> · {{ c.reserve }} {{ slotsText(q.reserve) }}</span>
            <span v-if="Object.keys(q.locks).length"> · {{ c.lock }} {{ Object.values(q.locks).map(name).join(' / ') }}</span>
            <span v-if="q.excluded.length"> · {{ c.exclude }} {{ q.excluded.length }}</span>
          </button>
        </div>
      </div>
      <div class="eb-actions">
        <SiteButton class="eb-mobile" @click="summary?.scrollIntoView({ block: 'start' })">
          {{ c.summary }} · {{ q.targets.length }}
        </SiteButton>
        <SiteButton v-if="running" variant="filled" icon="close" class="eb-grow" @click="cancel">{{ c.cancel }}</SiteButton>
        <SiteButton v-else variant="filled" icon="search" class="eb-grow" @click="search">
          {{ invalid ? c.selectCharm : c.search }}
        </SiteButton>
      </div>
    </aside>
  </div>
</template>
