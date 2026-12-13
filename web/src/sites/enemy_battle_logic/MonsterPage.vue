<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, onServerPrefetch, reactive, ref, shallowRef, watch } from "vue";
import Icon from "../../components/Icon.vue";
import LoadState from "../../components/LoadState.vue";
import SiteSelect from "../../components/SiteSelect.vue";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { formatDecimalText } from "../../composables/numbers";
import { useSeoMeta } from "../../composables/seo";
import { dataPath, documentTitle, monsterTranslator, useLocale } from "../../i18n";
import { createDecisionTree } from "./decision_tree";
import { localizeBattleTree, localizeFlow, monsterDisplayName } from "./localize";
import { createTechnicalGraph, type FlowDirection } from "./technical_graph";
import type { BattleGraph, BattleTable, BattleText, BattleTree, FlowDiagram, FlowInspection, MonsterIndex } from "./types";
import "./graph.css";

const props = defineProps<{ enemyId: string }>();
type Mode = "tree" | "flow";
const locale = useLocale();
const t = monsterTranslator(locale);
const indexPath = dataPath(locale, "enemy_battle_logic/index.json");
const textPath = (enemyId: string) => dataPath(locale, `enemy_battle_logic/${enemyId}/text.json`);
const highlightsKey = (enemyId: string) => `${locale}:monster:actions:${enemyId}`;

// The structural graph is shared. Load the technical flow only when its tab opens.
const graph = shallowRef<BattleGraph | null>(null);
const battleText = shallowRef<BattleText | null>(null);
const diagram = shallowRef<FlowDiagram | null>(null);
const error = ref<Error | null>(null);
const mode = ref<Mode>("tree");
let tree: ReturnType<typeof createDecisionTree> | null = null;
let flow: ReturnType<typeof createTechnicalGraph> | null = null;

// Decision tree view.
const treeViewport = ref<HTMLElement>();
const treeCanvas = ref<SVGSVGElement>();
const treeScene = ref<SVGGElement>();
const selection = ref<HTMLElement>();
const treeStatus = ref("");
const selected = ref(false);
const detailsOpen = ref(true);
const query = ref("");
const choices = reactive<Record<string, string>>({});
const openHints = reactive(new Set<string>());

// Flow chart view.
const flowViewport = ref<HTMLElement>();
const flowSvg = ref<SVGSVGElement>();
const flowScene = ref<SVGGElement>();
const minimap = ref<SVGSVGElement>();
const flowStatus = ref<string | null>(t("arranging"));
const flowZoom = ref(100);
const flowInfo = ref<FlowInspection | null>(null);
const table = ref("");
const entry = ref("");
const direction = ref<FlowDirection>("DOWN");
const directions = [
  { label: t("down"), value: "DOWN" }, { label: t("right"), value: "RIGHT" },
] as const;

const hasTree = computed(() => !!graph.value?.playerView);
const fields = computed(() =>
  Object.entries(graph.value?.playerView?.inputs ?? {}).flatMap(([key, field]) => {
    if (!field.options?.length) return [];
    return [{
      key, label: field.label || key, hint: field.hint && formatDecimalText(field.hint),
      extra: field.group === "timer" || field.group === "variable",
      options: [
        { label: t("any"), value: "" },
        ...field.options.map((option, index) => ({ label: formatDecimalText(option.label ?? String(option.value)), value: String(index) })),
      ],
    }];
  }),
);
const mainFields = computed(() => fields.value.filter((field) => !field.extra));
const extraFields = computed(() => fields.value.filter((field) => field.extra));
const tables = computed(() => diagram.value?.layout.children.map(group => ({ label: group.title, value: group.id })) ?? []);
const entryPoints = computed(() => {
  const value = diagram.value;
  if (!value) return [];
  return value.entryPoints.length
    ? value.entryPoints.map(point => ({ label: point.name || point.kind || point.target, value: point.target }))
    : [{ value: value.entry, label: t("currentEntry") }];
});
const scope = computed(() => {
  const coverage = graph.value?.coverage;
  if (!coverage) return "";
  return t("scope", coverage.localTables, coverage.nodes, coverage.completeLocalTables ?? 0,
    coverage.unknownFlowNodes ?? 0, coverage.unknownConditions ?? 0);
});

const ssr = useSsrDataContext();
const monsterIndex = shallowRef<MonsterIndex | null>(
  getPreloadedSlice<MonsterIndex>(indexPath, ssr) ??
    getCachedJson<MonsterIndex>(indexPath) ??
    null,
);
const summary = computed(() => monsterIndex.value?.monsters.find((m) => m.enemyId === props.enemyId) ?? null);
const staticActionNames = shallowRef<string[]>(
  getPreloadedSlice<string[]>(highlightsKey(props.enemyId), ssr) ?? [],
);
const missingLogic = computed(() => summary.value?.logicStatus === "missing");
const displayName = computed(() =>
  graph.value?.enemyName || (summary.value ? monsterDisplayName(summary.value) : props.enemyId),
);

onServerPrefetch(async () => {
  const indexData = await loadJson<MonsterIndex>(indexPath, ssr);
  setPreloadedSlice(indexPath, indexData, ssr);
  monsterIndex.value = indexData;
  if (!summary.value || missingLogic.value) return;
  const text = await loadJson<BattleText>(textPath(props.enemyId), ssr);
  staticActionNames.value = text.actions;
  setPreloadedSlice(highlightsKey(props.enemyId), text.actions, ssr);
});

useSeoMeta(() => {
  const monster = summary.value;
  const name = displayName.value;
  if (monster?.logicStatus === "missing") {
    return {
      title: documentTitle(locale, name),
      description: t("missingLogic"),
      breadcrumbName: name,
      indexable: false,
    };
  }
  if (monster) {
    return {
      title: documentTitle(locale, t("detailTitle", name, props.enemyId)),
      description: t("detailDescription", name, props.enemyId, monster.behaviorTables, monster.actions),
      ogType: "article",
      breadcrumbName: name,
    };
  }
  if (error.value || (monsterIndex.value && !summary.value)) {
    return {
      title: documentTitle(locale, t("missingTitle")),
      description: t("missingDescription", props.enemyId),
      indexable: false,
    };
  }
  return {};
});

function teardown() {
  flow?.destroy();
  tree = flow = null;
}

async function loadMonsterGraph(enemyId: string, isCurrent: () => boolean) {
  teardown();
  graph.value = diagram.value = null;
  battleText.value = null;
  error.value = null;
  selected.value = false;
  flowInfo.value = null;
  for (const key of Object.keys(choices)) delete choices[key];
  staticActionNames.value = getPreloadedSlice<string[]>(highlightsKey(enemyId)) ?? [];
  try {
    const indexData = monsterIndex.value ?? await loadJson<MonsterIndex>(indexPath);
    if (!isCurrent()) return;
    monsterIndex.value = indexData;
    if (!summary.value || missingLogic.value) return;

    const [tree, tables, text] = await Promise.all([
      loadJson<BattleTree>(`enemy_battle_logic/${enemyId}/tree.json`),
      loadJson<BattleTable[]>(`enemy_battle_logic/${enemyId}/tables.json`),
      loadJson<BattleText>(textPath(enemyId)),
    ]);
    if (!isCurrent()) return;
    battleText.value = text;
    graph.value = { ...localizeBattleTree(tree, text), tables };
    staticActionNames.value = text.actions;
    mode.value = tree.playerView ? "tree" : "flow";
    await nextTick();
    if (!isCurrent()) return;
    if (mode.value === "tree") startTree();
    else await startFlow();
  } catch (failure) {
    if (isCurrent()) error.value = failure instanceof Error ? failure : new Error(String(failure));
  }
}

onMounted(() => {
  watch(() => props.enemyId, (enemyId, _previousId, onCleanup) => {
    let current = true;
    onCleanup(() => { current = false; });
    void loadMonsterGraph(enemyId, () => current);
  }, { immediate: true });
});
onBeforeUnmount(teardown);

function startTree() {
  const { value: data } = graph;
  const viewport = treeViewport.value, canvas = treeCanvas.value, scene = treeScene.value, details = selection.value;
  if (!data?.playerView || !viewport || !canvas || !scene || !details) return;
  tree = createDecisionTree({
    t,
    graph: { ...data, playerView: data.playerView },
    viewport,
    canvas,
    scene,
    selection: details,
    onStatus: (text) => (treeStatus.value = text),
    onSelect: () => {
      selected.value = true;
      detailsOpen.value = true;
    },
  });
}
async function startFlow() {
  const enemyId = props.enemyId;
  const { value: text } = battleText;
  const { value: data } = graph;
  if (!text || !data) return;
  if (!diagram.value) {
    flowStatus.value = t("loadingFlow");
    const loaded = await loadJson<FlowDiagram>(`enemy_battle_logic/${enemyId}/flow.json`);
    if (data !== graph.value || flow) return;
    diagram.value = localizeFlow(loaded, text, locale, t);
  }
  const viewport = flowViewport.value, svg = flowSvg.value, scene = flowScene.value, mini = minimap.value;
  if (!viewport || !svg || !scene || !mini) return;
  flow = createTechnicalGraph({
    t,
    graph: data,
    diagram: diagram.value,
    viewport,
    svg,
    scene,
    mini,
    onStatus: (text) => (flowStatus.value = text),
    onZoom: (percent) => (flowZoom.value = percent),
    onInspect: (info) => {
      flowInfo.value = info;
      table.value = info.tableGuid;
    },
  });
  entry.value = entryPoints.value[0]?.value ?? "";
}
async function showMode(next: Mode) {
  mode.value = next;
  const currentGraph = graph.value;
  await nextTick();
  if (next === "flow" && !flow && currentGraph === graph.value) {
    startFlow().catch((failure: unknown) => {
      if (currentGraph === graph.value) {
        flowStatus.value = failure instanceof Error ? failure.message : String(failure);
      }
    });
  }
}
function choose(key: string, value: string) {
  choices[key] = value;
  tree?.setInput(key, value === "" ? null : Number(value));
}
function toggleHint(key: string) {
  if (openHints.has(key)) openHints.delete(key);
  else openHints.add(key);
}
</script>

<template>
  <p v-if="monsterIndex && !summary" class="empty-state">{{ t("missingDescription", enemyId) }}</p>
  <LoadState v-else-if="!summary" :error="error" :label="t('loading')" />
  <div v-else class="monster">
    <div class="monster-bar">
      <RouterLink class="icon-button small" :to="{ name: 'monsters' }" :aria-label="t('back')"><Icon name="back" /></RouterLink>
      <div class="monster-title">
        <h1>{{ displayName }}</h1>
        <span v-if="!missingLogic" class="mono">{{ enemyId }}</span>
      </div>
      <div v-if="graph && hasTree" class="button-group view-switch" role="group" :aria-label="t('view')">
        <button class="tonal-button" type="button" :aria-pressed="mode === 'tree'" @click="showMode('tree')">
          <Icon name="tree" /><span>{{ t("tree") }}</span>
        </button>
        <button class="tonal-button" type="button" :aria-pressed="mode === 'flow'" @click="showMode('flow')">
          <Icon name="flow" /><span>{{ t("flow") }}</span>
        </button>
      </div>
    </div>

    <p v-if="missingLogic" class="empty-state">{{ t("missingLogic") }}</p>
    <LoadState v-else-if="!graph || error" :error="error" :label="t('loading')" />

    <section v-if="graph && hasTree" v-show="mode === 'tree'" class="workspace-card surface">
      <div class="bar">
        <form class="bar-group search" role="search" @submit.prevent="tree?.search(query)">
          <label class="search-field small">
            <Icon name="search" />
            <input v-model="query" type="search" :placeholder="t('searchActions')" :aria-label="t('searchActions')" />
          </label>
          <button class="tonal-button" type="submit">{{ t("find") }}</button>
        </form>
        <div class="button-group">
          <button class="tonal-button" type="button" :title="t('expandLevel')" @click="tree?.expandLevel()"><Icon name="unfold" /><span class="label">{{ t("expandLevel") }}</span></button>
          <button class="tonal-button" type="button" :title="t('collapseAll')" @click="tree?.collapseAll()"><Icon name="fold" /><span class="label">{{ t("collapseAll") }}</span></button>
        </div>
        <div class="bar-group">
          <button class="icon-button small standard" type="button" :title="t('fit')" :aria-label="t('fit')" @click="tree?.fit()"><Icon name="fit" /></button>
          <button class="icon-button small standard" type="button" :title="t('zoomOut')" :aria-label="t('zoomOut')" @click="tree?.zoom(1 / 1.2)"><Icon name="minus" /></button>
          <button class="icon-button small standard" type="button" :title="t('zoomIn')" :aria-label="t('zoomIn')" @click="tree?.zoom(1.2)"><Icon name="plus" /></button>
        </div>
        <output class="bar-status" role="status">{{ treeStatus }}</output>
        <div class="bar-group end">
          <button class="tonal-button" type="button" :title="t('details')" :aria-pressed="detailsOpen" @click="detailsOpen = !detailsOpen"><Icon name="panel" /><span class="label">{{ t("details") }}</span></button>
          <button class="outlined-button" type="button" :title="t('svg')" @click="tree?.exportSvg()"><Icon name="download" /><span class="label">{{ t("svg") }}</span></button>
        </div>
      </div>
      <details v-if="fields.length" class="scenario">
        <summary><Icon name="tune" />{{ t("scenario") }}<span class="hint">{{ t("scenarioHint") }}</span></summary>
        <div class="inputs">
          <div v-for="field in mainFields" :key="field.key" class="input-field">
            <div class="input-head">
              <label :for="`input-${field.key}`">{{ field.label }}</label>
              <button
                v-if="field.hint"
                class="input-help icon-button standard"
                type="button"
                :aria-label="t('help')"
                :title="field.hint"
                :aria-expanded="openHints.has(field.key)"
                @click="toggleHint(field.key)"
              >?</button>
            </div>
            <SiteSelect :id="`input-${field.key}`" :label="field.label" :options="field.options"
              :model-value="choices[field.key] ?? ''" @update:model-value="choose(field.key, $event)" />
            <p v-if="field.hint && openHints.has(field.key)" class="input-hint">{{ field.hint }}</p>
          </div>
        </div>
        <details v-if="extraFields.length" class="inputs-extra">
          <summary>{{ t("timers") }}</summary>
          <div class="inputs">
            <div v-for="field in extraFields" :key="field.key" class="input-field">
              <div class="input-head">
                <label :for="`input-${field.key}`">{{ field.label }}</label>
                <button
                  v-if="field.hint"
                  class="input-help icon-button standard"
                  type="button"
                  :aria-label="t('help')"
                  :title="field.hint"
                  :aria-expanded="openHints.has(field.key)"
                  @click="toggleHint(field.key)"
                >?</button>
              </div>
              <SiteSelect :id="`input-${field.key}`" :label="field.label" :options="field.options"
                :model-value="choices[field.key] ?? ''" @update:model-value="choose(field.key, $event)" />
              <p v-if="field.hint && openHints.has(field.key)" class="input-hint">{{ field.hint }}</p>
            </div>
          </div>
        </details>
      </details>
      <div class="graph-body" :class="{ 'no-details': !detailsOpen }">
        <div ref="treeViewport" class="canvas" tabindex="0" :aria-label="t('treeCanvas')">
          <svg ref="treeCanvas" xmlns="http://www.w3.org/2000/svg" role="img" :aria-label="t('canvas')"><g ref="treeScene" /></svg>
          <div class="legend">
            <span class="k-condition">{{ t("condition") }}</span><span class="k-weighted_random">{{ t("weightedRandom") }}</span><span class="k-action">{{ t("action") }}</span
            ><span class="k-mutation">{{ t("mutation") }}</span><span class="k-unknown">{{ t("unknown") }}</span><span class="k-ref">{{ t("ref") }}</span>
          </div>
        </div>
        <aside class="side">
          <div v-if="!selected" class="selection">
            <h3>{{ t("clickNode") }}</h3>
            <p class="note">{{ t("expandHelp") }}</p>
          </div>
          <div ref="selection" class="selection" />
          <details class="help" open>
            <summary>{{ t("readTree") }}</summary>
            <ul>
              <li>{{ t("treePath") }}</li>
              <li>{{ t("distanceUnit") }}</li>
              <li>{{ t("weightHelp") }}</li>
              <li>{{ t("requestHelp") }}</li>
              <li>{{ t("referenceHelp") }}</li>
            </ul>
          </details>
        </aside>
      </div>
    </section>

    <section v-if="graph" v-show="mode === 'flow'" class="workspace-card surface">
      <div class="bar">
        <div class="bar-group">
          <button class="tonal-button" type="button" :title="t('fit')" @click="flow?.fit()"><Icon name="fit" /><span class="label">{{ t("fit") }}</span></button>
          <button class="tonal-button" type="button" :title="t('focusEntry')" @click="flow?.focusEntry()"><Icon name="target" /><span class="label">{{ t("focusEntry") }}</span></button>
        </div>
        <div class="bar-group">
          <button class="icon-button small standard" type="button" :title="t('zoomOut')" :aria-label="t('zoomOut')" @click="flow?.zoom(1 / 1.3)"><Icon name="minus" /></button>
          <button class="icon-button small standard" type="button" :title="t('zoomIn')" :aria-label="t('zoomIn')" @click="flow?.zoom(1.3)"><Icon name="plus" /></button>
          <output class="bar-status">{{ flowZoom }}%</output>
        </div>
        <div class="bar-field">
          <label for="flow-entry">{{ t("entry") }}</label>
          <SiteSelect id="flow-entry" v-model="entry" class="flow-select" :label="t('entry')" :options="entryPoints"
            @update:model-value="flow?.focus($event)" />
        </div>
        <div class="bar-field">
          <label for="flow-table">{{ t("table") }}</label>
          <SiteSelect id="flow-table" v-model="table" class="flow-select" :label="t('table')" :options="tables"
            @update:model-value="flow?.showTable($event)" />
        </div>
        <div class="bar-field">
          <label for="flow-direction">{{ t("direction") }}</label>
          <SiteSelect id="flow-direction" v-model="direction" class="flow-select" :label="t('direction')" :options="directions"
            @update:model-value="flow?.setDirection($event)" />
        </div>
        <div class="bar-group end">
          <button class="outlined-button" type="button" :title="t('svg')" @click="flow?.download()"><Icon name="download" /><span class="label">{{ t("svg") }}</span></button>
        </div>
      </div>
      <div class="graph-body">
        <div ref="flowViewport" class="canvas dotted" tabindex="0" :aria-label="t('flowCanvas')">
          <svg ref="flowSvg" xmlns="http://www.w3.org/2000/svg" role="img" :aria-label="t('allTables')">
            <defs>
              <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path d="M0,0 L10,5 L0,10 z" fill="context-stroke" />
              </marker>
            </defs>
            <g ref="flowScene" class="scene" />
          </svg>
          <div v-if="flowStatus" class="canvas-status" role="status">{{ flowStatus }}</div>
          <svg ref="minimap" class="minimap" :aria-label="t('minimap')" xmlns="http://www.w3.org/2000/svg" />
          <div class="legend tech">
            <span class="role-true">{{ t("yes") }}</span><span class="role-false">{{ t("no") }}</span><span class="role-random">{{ t("weightChoice") }}</span
            ><span class="role-call">{{ t("call") }}</span><span class="role-resume">{{ t("resume") }}</span><span class="kind-unknown">{{ t("unverified") }}</span>
          </div>
        </div>
        <aside class="side">
          <div class="selection">
            <small class="kicker">{{ flowInfo?.kicker ?? t("nodeDetails") }}</small>
            <h3>{{ flowInfo?.title ?? t("pickNode") }}</h3>
            <p class="note">{{ flowInfo?.summary ?? t("flowIntro") }}</p>
            <button v-if="flowInfo?.call" class="tonal-button" type="button" @click="flow?.followCall(flowInfo.call.target)">
              {{ flowInfo.call.label }}
            </button>
            <details v-if="flowInfo">
              <summary>{{ t("rawEvidence") }}</summary>
              <pre>{{ flowInfo.detail }}</pre>
            </details>
          </div>
          <details class="help" open>
            <summary>{{ t("help") }}</summary>
            <ul>
              <li>{{ scope }}</li>
              <li>{{ t("lines") }}</li>
              <li>{{ t("flowWeights") }}</li>
            </ul>
          </details>
        </aside>
      </div>
    </section>

    <details v-if="summary.logicStatus !== 'missing'" :key="enemyId" class="about surface">
      <summary>{{ t("actionReferences") }}</summary>
      <p>
        {{ t("detailDescription", displayName, enemyId, summary.behaviorTables, summary.actions) }}
      </p>
      <p v-if="staticActionNames.length">
        {{ t("highlights", staticActionNames.join(t("listSeparator"))) }}
      </p>
      <details v-if="graph?.actionNameCatalog">
        <summary>{{ t("catalog") }}</summary>
        <p>{{ graph.actionNameCatalog.boundary }}</p>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr><th>{{ t("shellUid") }}</th><th>{{ t("sourceName") }}</th><th>{{ t("sourceComment") }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in graph.actionNameCatalog.shellCatalog" :key="row.uniqueId">
                <td class="mono">{{ row.uniqueId }}</td><td>{{ row.name }}</td><td>{{ row.comment }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </details>
      <p>
        {{ t("layoutCredit") }}
        <a href="https://github.com/kieler/elkjs" target="_blank" rel="noopener noreferrer">elkjs 0.11.1</a>
        {{ t("layoutCreditEnd") }} (<a href="https://www.eclipse.org/legal/epl-2.0/" target="_blank" rel="noopener noreferrer">EPL-2.0</a>).
      </p>
    </details>
  </div>
</template>
