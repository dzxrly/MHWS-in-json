<script setup lang="ts">
import { computed, nextTick, onMounted, onServerPrefetch, ref, shallowRef, watch } from "vue";
import { useRouter } from "vue-router";
import Icon from "../../components/Icon.vue";
import LoadState from "../../components/LoadState.vue";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { formatDecimalText } from "../../composables/numbers";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { dataPath, documentTitle, interpolate, messages, useLocale } from "../../i18n";
import SkillEffect from "./SkillEffect.vue";
import type { Skill, SkillLevelColumn } from "./types";

interface SkillListItem {
  id: string;
  name: string;
  ja: string;
  category: string;
  effectCount: number;
  search: string;
}

interface SkillsState {
  categories: string[];
  items: SkillListItem[];
  fullById: Map<string, Skill> | null;
  preloadCurrent: Skill | null;
}

interface SkillsPreload {
  categories: string[];
  items: Omit<SkillListItem, "search">[];
  current: Skill | null;
}

const props = defineProps({ skillId: { type: String, default: "" } });
const router = useRouter();
const ssr = useSsrDataContext();
const locale = useLocale();
const copy = messages(locale).skill_details;
const pageTitle = copy.title;
const skillsPath = dataPath(locale, "skill_details/skills.json");

function toFullState(loaded: { categories: string[]; skills: Skill[] }): SkillsState {
  const items: SkillListItem[] = loaded.skills.map((skill) => ({
    id: skill.id,
    name: skill.name,
    ja: skill.ja,
    category: skill.category,
    effectCount: skill.effects.length,
    search: [
      skill.name,
      skill.ja,
      skill.id,
      skill.explain,
      skill.category,
      skill.overLimitNote,
      skill.overLimitNote ? copy.overLimit : "",
      ...skill.levels.map((level) => level.explain),
      ...skill.effects.flatMap((e) => [
        e.name,
        e.code,
        ...Object.values(e.meaning),
        ...e.rows.flatMap((r) => [r.applies, r.situation]),
      ]),
    ]
      .join("\n")
      .toLocaleLowerCase(),
  }));
  return {
    categories: loaded.categories,
    items,
    fullById: new Map(loaded.skills.map((s) => [s.id, s])),
    preloadCurrent: null,
  };
}

function toPreload(loaded: { categories: string[]; skills: Skill[] }, skillId: string): SkillsPreload {
  const found = skillId
    ? loaded.skills.find((s) => s.id === skillId) ?? null
    : loaded.skills.find((s) => s.effects.length) ?? loaded.skills[0] ?? null;
  return {
    categories: loaded.categories,
    items: loaded.skills.map((s) => ({
      id: s.id,
      name: s.name,
      ja: s.ja,
      category: s.category,
      effectCount: s.effects.length,
    })),
    current: found,
  };
}

function fromPreload(preload: SkillsPreload): SkillsState {
  return {
    categories: preload.categories,
    items: preload.items.map((item) => ({
      ...item,
      search: `${item.name}\n${item.ja}\n${item.id}\n${item.category}`.toLocaleLowerCase(),
    })),
    fullById: null,
    preloadCurrent: preload.current,
  };
}

const preloadKey = computed(() => `skills:page:${locale}:${props.skillId}`);
function initialSkillsState(): SkillsState | null {
  const full = getCachedJson<{ categories: string[]; skills: Skill[] }>(skillsPath);
  if (full) return toFullState(full);
  const preloaded = getPreloadedSlice<SkillsPreload>(preloadKey.value, ssr);
  if (preloaded) return fromPreload(preloaded);
  return null;
}

const data = shallowRef<SkillsState | null>(initialSkillsState());
const error = ref<Error | null>(null);
const query = ref("");
const category = ref("");
const initialTarget = data.value
  ? data.value.fullById
    ? (props.skillId ? data.value.fullById.get(props.skillId) : [...data.value.fullById.values()].find((s) => s.effects.length) ?? [...data.value.fullById.values()][0])
    : data.value.preloadCurrent
  : null;
const showEmpty = ref(Boolean(initialTarget && !initialTarget.effects.length));
const list = ref<HTMLElement | null>(null);
const detail = ref<HTMLElement | null>(null);
const heading = ref<HTMLElement | null>(null);
usePageHeader(pageTitle, heading);

onServerPrefetch(async () => {
  const loaded = await loadJson<{ categories: string[]; skills: Skill[] }>(skillsPath, ssr);
  const preload = toPreload(loaded, props.skillId);
  setPreloadedSlice(preloadKey.value, preload, ssr);
  data.value = fromPreload(preload);
  if (preload.current && !preload.current.effects.length) {
    showEmpty.value = true;
  }
});

onMounted(() => {
  if (!getCachedJson(skillsPath)) {
    loadJson<{ categories: string[]; skills: Skill[] }>(skillsPath).then(
      (loaded) => {
        data.value = toFullState(loaded);
        if (current.value && !current.value.effects.length) showEmpty.value = true;
      },
      (failure) => {
        if (!data.value) error.value = failure;
      },
    );
  }
});

const current = computed<Skill | null>(() => {
  if (!data.value) return null;
  if (data.value.fullById) {
    if (props.skillId) return data.value.fullById.get(props.skillId) ?? null;
    for (const skill of data.value.fullById.values()) {
      if (skill.effects.length) return skill;
    }
    return data.value.fullById.values().next().value ?? null;
  }
  return data.value.preloadCurrent;
});
const describedLevels = computed(() => current.value?.levels.filter((level) => level.explain.trim()) ?? []);
const levelColumns = computed<SkillLevelColumn[]>(() => {
  const skill = current.value;
  if (!skill) return [];
  const overLimitLevels = new Set(skill.levels.filter((level) => level.overLimit).map((level) => level.level));
  return skill.levelColumns.map((level) => {
    const from = level === skill.overLimitFrom;
    return {
      level,
      label: interpolate(from ? copy.levelFromLabel : copy.levelLabel, { level }),
      overLimit: from || overLimitLevels.has(level),
    };
  });
});
const overLimitColumns = computed(() => levelColumns.value.filter((column) => column.overLimit));
const missingSkill = computed(() => Boolean(data.value && props.skillId && !current.value));
const withEffects = computed(() => data.value?.items.filter((s) => s.effectCount > 0).length ?? 0);

useSeoMeta(() => {
  if (!data.value) return {};
  const skill = current.value;
  if (!props.skillId) {
    if (!skill) return { indexable: false };
    return {
      description: interpolate(copy.catalogSeo, { total: data.value.items.length, have: withEffects.value }),
      canonicalPath: router.resolve({ name: "skill_details", params: { skillId: skill.id } }).path,
      breadcrumbName: skill.name,
    };
  }
  if (!skill) {
    return {
      title: documentTitle(locale, copy.notFound, pageTitle),
      description: interpolate(copy.missingSeo, { id: props.skillId }),
      indexable: false,
    };
  }
  const hasEffects = skill.effects.length > 0;
  const effectNames = skill.effects.slice(0, 4).map((e) => e.name);
  const fields = {
    name: skill.name,
    category: skill.category,
    explanation: skill.probeNote || skill.explain || (hasEffects ? "" : copy.noEffectsSeo),
    effects: effectNames.join(copy.effectSeparator),
  };
  const description = skill.probedLevels || (hasEffects && overLimitColumns.value.length)
    ? interpolate(copy.skillSeoWithoutCap, fields)
    : hasEffects
      ? interpolate(copy.skillSeo, {
          ...fields,
          level: skill.levelColumns.length ? Math.max(...skill.levelColumns) : skill.levels.length,
        })
      : interpolate(copy.skillSeoWithoutEffects, fields);
  const titleName = skill.ja && skill.ja !== skill.name ? interpolate(copy.nameWithJa, { name: skill.name, ja: skill.ja }) : skill.name;
  return {
    title: documentTitle(locale, titleName, pageTitle),
    description,
    indexable: hasEffects,
    ogType: "article",
    breadcrumbName: skill.name,
  };
});

const groups = computed(() => {
  const text = query.value.trim().toLocaleLowerCase();
  const { categories, items } = data.value ?? { categories: [], items: [] };
  return categories
    .map((name) => ({
      name,
      skills: items.filter(
        (s) => s.category === name && (showEmpty.value || s.effectCount > 0) && (!category.value || s.category === category.value) && (!text || s.search.includes(text)),
      ),
    }))
    .filter((group) => group.skills.length);
});
const shown = computed(() => groups.value.reduce((n, group) => n + group.skills.length, 0));
const total = computed(() => data.value?.items.filter((s) => showEmpty.value || s.effectCount > 0).length ?? 0);

watch(
  () => data.value && current.value,
  async (skill, previous) => {
    if (!skill || typeof window === "undefined") return;
    await nextTick();
    // Keep the chosen skill in view in the list; on narrow screens the list
    // sits above the detail, so move to the detail instead.
    const box = list.value;
    const link = box?.querySelector<HTMLElement>('[aria-current="page"]');
    if (box && link) {
      if (link.offsetTop < box.scrollTop + 30 || link.offsetTop + link.offsetHeight > box.scrollTop + box.clientHeight)
        box.scrollTop = link.offsetTop - box.clientHeight / 2;
    }
    if (previous && matchMedia("(max-width: 899px)").matches) {
      const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
      detail.value?.scrollIntoView({ behavior });
    }
  },
  { immediate: true },
);
</script>

<template>
  <div class="page skills-page">
    <div ref="heading" class="page-heading">
      <div>
        <p class="page-title">{{ pageTitle }}</p>
      </div>
      <span v-if="data" class="count-label">{{ interpolate(copy.count, { total: data.items.length, have: withEffects }) }}</span>
    </div>
    <LoadState v-if="!data" :error="error" />
    <div v-else class="skills-layout">
      <aside class="skill-nav surface">
        <div class="filters">
          <label class="search-field small">
            <Icon name="search" />
            <input v-model="query" type="search" :placeholder="copy.search" :aria-label="copy.search" autocomplete="off" />
          </label>
          <div class="chips" role="group" :aria-label="copy.category">
            <button
              v-for="name in ['', ...data.categories]"
              :key="name"
              class="chip small"
              type="button"
              :aria-pressed="category === name"
              @click="category = name"
            >
              {{ name || copy.all }}
            </button>
          </div>
          <label class="switch"><input v-model="showEmpty" type="checkbox" />{{ copy.showEmpty }}</label>
          <output class="count-label" aria-live="polite">{{ interpolate(shown === total ? copy.total : copy.shown, { count: shown, total }) }}</output>
        </div>
        <nav ref="list" class="skill-list" :aria-label="copy.list">
          <section v-for="group in groups" :key="group.name">
            <h2>{{ group.name }} · {{ group.skills.length }}</h2>
            <RouterLink
              v-for="skill in group.skills"
              :key="skill.id"
              :to="{ name: 'skill_details', params: { skillId: skill.id } }"
              class="nav-option"
              :class="{ empty: !skill.effectCount }"
              :aria-current="skill.id === current?.id ? 'page' : undefined"
            >
              <span class="name">{{ skill.name }}</span>
              <span class="n">{{ skill.effectCount ? interpolate(skill.effectCount === 1 ? copy.singleEffect : copy.effects, { count: skill.effectCount }) : copy.noValues }}</span>
            </RouterLink>
          </section>
          <p v-if="!shown" class="empty-state">{{ copy.empty }}</p>
        </nav>
      </aside>
      <div v-if="current" ref="detail" class="skill-detail">
        <header class="skill-head surface">
          <p class="kicker mono">{{ current.category }} · {{ current.id }}</p>
          <h1>{{ current.name }}<span v-if="current.ja && current.ja !== current.name" class="ja" lang="ja">{{ current.ja }}</span></h1>
          <p v-if="current.explain" class="explain">{{ formatDecimalText(current.explain) }}</p>
          <section v-if="overLimitColumns.length" class="over-limit-summary">
            <h2>{{ copy.overLimit }} · {{ overLimitColumns.map((column) => column.label).join(" / ") }}</h2>
            <p v-if="current.overLimitNote">{{ formatDecimalText(current.overLimitNote) }}</p>
            <p>{{ copy.overLimitUnlock }}</p>
            <p v-if="current.overLimitFrom !== undefined">{{ copy.overLimitFromHint }}</p>
            <dl v-if="!current.effects.length" class="over-limit-values">
              <div v-for="column in overLimitColumns" :key="column.level">
                <dt>{{ column.label }}</dt>
                <dd>{{ copy.hiddenValue }}</dd>
              </div>
            </dl>
          </section>
          <p v-if="current.probedLevels" class="aside-note">{{ current.probeNote }}</p>
          <p v-if="current.mappedSkill" class="aside-note">
            {{ copy.mapped }}<RouterLink class="mapped-skill" :to="{ name: 'skill_details', params: { skillId: current.mappedSkill.id } }">{{ interpolate(copy.nameWithJa, { name: current.mappedSkill.name, ja: current.mappedSkill.id }) }}</RouterLink>{{ copy.mappedNote }}
          </p>
          <p v-for="reference in current.resourceOpenSkills || []" :key="`${reference.id}-${reference.level}`" class="aside-note">
            {{ interpolate(copy.reference, { name: reference.name, id: reference.id, level: reference.level }) }}
          </p>
          <p v-if="current.openSkills" class="aside-note">{{ copy.openSkills }}{{ current.openSkills }}</p>
          <p v-for="note in current.notes" :key="note" class="aside-note">{{ note }}</p>
          <ul v-if="describedLevels.length" class="levels">
            <li v-for="level in describedLevels" :key="level.level">
              <b>
                {{ interpolate(copy.levelLabel, { level: level.level }) }}
                <small v-if="level.overLimit" class="level-kind">{{ copy.overLimitColumn }}</small>
              </b>
              <span>{{ formatDecimalText(level.explain) }}</span>
            </li>
          </ul>
        </header>
        <div v-if="current.effects.length" class="effects">
          <SkillEffect v-for="effect in current.effects" :key="effect.key" :effect="effect" :columns="levelColumns" />
        </div>
        <p v-else-if="current.mappedSkill" class="no-values">{{ copy.mappedValues }}</p>
        <p v-else-if="!overLimitColumns.length" class="no-values">{{ copy.missingValues }}</p>
      </div>
      <div v-else-if="missingSkill" class="skill-detail">
        <div class="surface skill-head">
          <h1>{{ copy.notFound }}</h1>
          <p class="explain">{{ interpolate(copy.missingSeo, { id: props.skillId }) }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.skills-page {
  max-width: 1360px;
}
.skills-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}
.skill-nav {
  position: sticky;
  top: calc(var(--header-height) + 16px);
  height: calc(100dvh - var(--header-height) - 32px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.filters {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 18px 18px 14px;
  border-bottom: 1px solid var(--divider);
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.skill-list {
  position: relative;
  flex: 1;
  overflow-y: auto;
  padding: 0 10px 20px;
}
/* Each category header covers the list's side padding and stays opaque
   while its own items scroll under it. */
.skill-list h2 {
  position: sticky;
  top: 0;
  z-index: 1;
  margin: 0 -10px;
  padding: 12px 22px 6px;
  background: var(--surface);
  color: var(--primary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 1px;
}
.skill-list a {
  gap: 8px;
}
.skill-list .n {
  color: var(--on-surface-variant);
  font-size: 12px;
  font-weight: 400;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.skill-list a.empty:not([aria-current="page"]) .name {
  color: var(--on-surface-variant);
}
.skill-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
  scroll-margin-top: calc(var(--header-height) + 16px);
}
.skill-head {
  padding: 28px 30px 24px;
}
.kicker {
  color: var(--on-surface-variant);
  font-size: 12px;
}
.skill-head h1,
.skill-head h2 {
  margin-top: 4px;
  font-size: 30px;
  font-weight: 750;
  letter-spacing: -0.8px;
  line-height: 1.35;
}
.skill-head .ja {
  margin-left: 12px;
  color: var(--on-surface-variant);
  font-size: 15px;
  font-weight: 400;
  letter-spacing: 0;
}
.explain {
  margin-top: 10px;
  font-size: 15px;
  line-height: 1.8;
}
.over-limit-summary {
  margin-top: 14px;
  padding: 12px 16px;
  border-radius: var(--shape-l);
  background: var(--tertiary-container);
  color: var(--on-tertiary-container);
  font-size: 13.5px;
  line-height: 1.6;
}
.skill-head .over-limit-summary h2 {
  margin: 0 0 4px;
  font-size: 15px;
  letter-spacing: normal;
}
.over-limit-values {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin: 8px 0 0;
}
.over-limit-values div {
  display: flex;
  gap: 8px;
}
.over-limit-values dt {
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}
.over-limit-values dd {
  margin: 0;
}
.aside-note {
  margin-top: 6px;
  color: var(--on-surface-variant);
  font-size: 13px;
}
.mapped-skill {
  color: var(--primary);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.levels {
  margin: 16px 0 0;
  padding: 14px 18px;
  list-style: none;
  display: grid;
  gap: 6px;
  border-radius: var(--shape-l-plus);
  background: var(--surface-high);
}
.levels li {
  display: grid;
  grid-template-columns: 52px 1fr;
  gap: 8px;
  color: var(--on-surface-variant);
  font-size: 13.5px;
  line-height: 1.7;
}
.levels b {
  color: var(--primary);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}
.levels .level-kind {
  display: block;
  font-size: 11px;
}
.effects {
  display: grid;
  gap: 16px;
}
.no-values {
  padding: 18px 22px;
  border: 1px dashed var(--outline-variant);
  border-radius: var(--radius);
  color: var(--on-surface-variant);
}
@media (max-width: 899px) {
  .skills-layout {
    grid-template-columns: 1fr;
  }
  .skill-nav {
    position: static;
    height: auto;
  }
  .skill-list {
    max-height: 44vh;
  }
  .skill-head {
    padding: 22px;
  }
  .skill-head h1,
  .skill-head h2 {
    font-size: 24px;
  }
}
</style>
