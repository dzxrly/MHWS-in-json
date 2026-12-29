<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { GameIcon, SiteButton, SiteChip, SiteSwitch } from "../../components";
import { formatNumber as fmt } from "../../composables/numbers";
import { messages, useLocale } from "../../i18n";
import { atDistance, skillRange } from "./range";
import { weaponIcons, type ShotRange, type Weapon } from "./types";

const props = defineProps<{
  ranges: { key: Weapon; name: string; range: ShotRange }[];
  name: string;
  skill: number;
  skillName?: string;
  aimRate: number;
}>();
const copy = messages(useLocale()).bowgun_ammo;
const distance = defineModel<number>("distance", { required: true });
const compare = ref<Weapon | "current">("current");
const aim = ref(false);
const svg = ref<SVGSVGElement>();
const width = ref(980);
const compact = computed(() => width.value < 610);
const rowHeight = computed(() => 148 + (compact.value ? 22 : 0) + (aim.value ? 48 : 0));
const legendTop = computed(() => 72 + rows.value.length * rowHeight.value);
const legendColumns = computed(() => compact.value ? 1 : 3);
const height = computed(() => legendTop.value + 24 * Math.ceil(legend.value.length / legendColumns.value) + 8);
const pad = 34;
const zoneColor = {
  near: "var(--tertiary)",
  optimal: "var(--primary)",
  far: "var(--outline)",
};
let observer: ResizeObserver;
let resizeFrame = 0;
onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    const nextWidth = Math.max(360, Math.floor(entry.contentRect.width));
    cancelAnimationFrame(resizeFrame);
    // Updating the viewBox also changes the observed SVG's height.
    if (nextWidth !== width.value) {
      resizeFrame = requestAnimationFrame(() => { width.value = nextWidth; });
    }
  });
  observer.observe(svg.value!);
});
onBeforeUnmount(() => {
  observer.disconnect();
  cancelAnimationFrame(resizeFrame);
});

const focus = computed(() => props.ranges.find((item) => item.key === compare.value));
watch(focus, (gun) => { if (!gun) compare.value = "current"; });

const rows = computed(() => {
  const single = focus.value;
  const selected = single
    ? single.range.skill.map((_, level) => ({ ...single, level }))
    : props.ranges.map((item) => ({ ...item, level: props.skill }));
  return selected.map(({ key, name, range, level }) => {
    const { start, end, stop, length } = skillRange(range, level);
    const base = skillRange(range, 0);
    const limit = Math.fround(range.limit);
    const { rates } = range;
    const marks = [...new Set([0, start, end, limit])].sort((a, b) => a - b);
    const segments = [
      { from: 0, to: Math.min(start, limit), rate: rates[0], color: zoneColor.near, weight: 4 },
      { from: start, to: stop, rate: rates[1], color: zoneColor.optimal, weight: 10 },
      { from: stop, to: limit, rate: rates[2], color: zoneColor.far, weight: 4 },
    ].filter((segment) => segment.to > segment.from);
    const aimLimit = limit * props.aimRate;
    return {
      key, name, level, start, end, limit, base, marks, segments, length,
      gain: length - base.length,
      aimStart: start / props.aimRate, aimStop: Math.min(end * props.aimRate, aimLimit), aimLimit,
      current: atDistance(range, level, distance.value),
    };
  });
});

const legend = computed<{ label: string; color: string; weight: number; dashed?: boolean; marker?: boolean }[]>(() => {
  const items = [
    { label: copy.near, color: zoneColor.near, weight: 4 },
    { label: copy.optimal, color: zoneColor.optimal, weight: 10 },
    { label: copy.far, color: zoneColor.far, weight: 4 },
    { label: copy.reference, color: zoneColor.optimal, weight: 2, dashed: true },
  ];
  return rows.value.some(({ start, end, limit }) => start > limit || end > limit)
    ? [...items, { label: copy.parameter, color: zoneColor.optimal, weight: 2, marker: true }]
    : items;
});

const bounds = computed(() => rows.value.flatMap((row) => row.marks));
const maximum = computed(() => Math.max(
  1, ...bounds.value, ...rows.value.map((row) => row.aimLimit), ...props.ranges.map((item) => item.range.limit),
) * 1.05);
const x = (value: number) => pad + value / maximum.value * (width.value - 2 * pad);
const ticks = computed(() => {
  const count = compact.value ? 4 : 8;
  const step = Math.ceil(maximum.value / count);
  return Array.from({ length: Math.floor(maximum.value / step) + 1 }, (_, i) => i * step);
});

// Keep labels in order, with leaders back to the exact positions on the ruler.
function spread(values: number[]) {
  let next = pad;
  return values.map((value, i) => {
    const right = width.value - pad - (values.length - 1 - i) * 74;
    const point = Math.min(right, Math.max(next, x(value)));
    next = point + 74;
    return point;
  });
}

const plotted = computed(() => rows.value.map((row) => {
  const marks = spread(row.marks);
  const middle = row.segments.map(({ from, to }) => (from + to) / 2);
  const rates = spread(middle);
  return {
    ...row,
    marks: row.marks.map((value, i) => ({ value, label: marks[i] })),
    segments: row.segments.map((segment, i) => ({ ...segment, anchor: x(middle[i]), label: rates[i] })),
  };
}));

function move(event: PointerEvent) {
  const chart = svg.value!;
  if (event.type === "pointerdown") {
    if (event.button !== 0) return;
    chart.setPointerCapture(event.pointerId);
  } else if (!chart.hasPointerCapture(event.pointerId)) return;
  const rect = chart.getBoundingClientRect();
  const point = (event.clientX - rect.left) * width.value / rect.width;
  const nearest = bounds.value.reduce((a, b) => Math.abs(x(a) - point) < Math.abs(x(b) - point) ? a : b);
  const fraction = (point - pad) / (width.value - 2 * pad);
  distance.value = Math.abs(x(nearest) - point) < 5
    ? nearest : Math.max(0, Math.min(1, fraction)) * maximum.value;
}

const draft = ref<string>();
const inputText = computed(() => draft.value ?? fmt(distance.value).replaceAll(",", ""));
function enterDistance(event: Event) {
  draft.value = (event.target as HTMLInputElement).value;
  const value = draft.value.trim().replace(",", ".");
  if (/^(?:\d+\.?\d*|\.\d+)$/.test(value) && Number.isFinite(Number(value))) {
    distance.value = Number(value);
  }
}

function download() {
  const original = svg.value!;
  const clone = original.cloneNode(true) as SVGSVGElement;
  const style = getComputedStyle(original);
  for (const token of ["surface-lowest", "on-surface", "on-surface-variant", "primary", "tertiary", "outline", "outline-variant"]) {
    clone.style.setProperty("--" + token, style.getPropertyValue("--" + token));
  }
  clone.style.fontFamily = style.fontFamily;
  clone.setAttribute("width", String(width.value));
  clone.setAttribute("height", String(height.value));
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml" }));
  link.download = props.name + ".svg";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
</script>

<template>
  <section class="surface chart">
    <header>
      <h2>{{ copy.chart }}</h2>
      <SiteButton variant="text" icon="download" @click="download">{{ copy.export }}</SiteButton>
    </header>
    <div class="tools">
      <div v-if="skillName" class="choices" role="group" :aria-label="copy.chart">
        <SiteChip :pressed="!focus" @click="compare = 'current'">
          {{ ranges.length > 1 ? copy.compare : copy.currentLevel }}
        </SiteChip>
        <SiteChip v-for="gun in ranges" :key="gun.key" :pressed="focus?.key === gun.key" @click="compare = gun.key">
          <GameIcon :name="weaponIcons[gun.key]" />
          {{ gun.name }} · Lv.0–4
        </SiteChip>
      </div>
      <SiteSwitch v-model="aim">{{ copy.aim }}</SiteSwitch>
    </div>
    <div class="control">
      <label for="ammo-distance">{{ copy.distance }}</label>
      <input
        type="range" :aria-label="copy.distance" min="0" :max="maximum" step="any"
        :value="distance" @input="distance = ($event.target as HTMLInputElement).valueAsNumber"
      />
      <input
        id="ammo-distance" type="text" inputmode="decimal" :value="inputText"
        @input="enterDistance" @blur="draft = undefined" @keydown.enter="($event.target as HTMLInputElement).blur()"
      />
    </div>
    <svg
      ref="svg" :viewBox="`0 0 ${width} ${height}`" role="img" :aria-label="copy.chart"
      font-size="14" fill="var(--on-surface)" @pointerdown="move" @pointermove="move"
    >
      <rect width="100%" height="100%" rx="18" fill="var(--surface-lowest)" />
      <text x="16" y="25" font-weight="700">{{ name }}</text>
      <text :x="width - 16" y="25" text-anchor="end" fill="var(--primary)" font-weight="700">{{ fmt(distance) }}</text>
      <g v-for="tick in ticks" :key="tick">
        <text :x="x(tick)" y="51" text-anchor="middle" fill="var(--on-surface-variant)">{{ fmt(tick) }}</text>
        <line :x1="x(tick)" :x2="x(tick)" y1="59" :y2="legendTop - 16" stroke="var(--outline-variant)" />
      </g>
      <line :x1="pad" :x2="width - pad" y1="59" y2="59" stroke="var(--outline)" />
      <g v-for="(row, i) in plotted" :key="row.key + row.level" :transform="`translate(0 ${72 + i * rowHeight})`">
        <text x="16" y="17" font-weight="700">
          {{ row.name }} <tspan v-if="skillName">· Lv.{{ row.level }} {{ row.level === 4 ? copy.over : "" }}</tspan>
        </text>
        <text :x="compact ? 16 : width - 16" :y="compact ? 38 : 17" :text-anchor="compact ? 'start' : 'end'" font-size="13">
          {{ copy.length }} {{ fmt(row.length) }} ({{ row.gain > 0 ? "+" : "" }}{{ fmt(row.gain) }}) ·
          {{ copy.limit }} {{ fmt(row.limit) }} · {{ row.current.rate == null ? copy.outside : "×" + fmt(row.current.rate) }}
        </text>
        <g :transform="`translate(0 ${compact ? 94 : 72})`" text-anchor="middle">
          <g v-for="segment in row.segments" :key="segment.from" :fill="segment.color">
            <line
              :x1="x(segment.from)" :x2="x(segment.to)" y1="0" y2="0"
              :stroke="segment.color" :stroke-width="segment.weight"
            />
            <line :x1="segment.anchor" :x2="segment.label" y1="-6" y2="-20" stroke="var(--outline)" />
            <text :x="segment.label" y="-25" font-weight="700">×{{ fmt(segment.rate) }}</text>
          </g>
          <line
            v-if="row.base.start <= row.base.stop" :x1="x(row.base.start)" :x2="x(row.base.stop)" y1="12" y2="12"
            stroke="var(--primary)" stroke-width="2" stroke-dasharray="5 4"
          />
          <g v-for="mark in row.marks" :key="mark.value">
            <circle :cx="x(mark.value)" cy="0" r="4" stroke="var(--primary)" stroke-width="2"
              :fill="mark.value > row.limit ? 'var(--surface-lowest)' : 'var(--primary)'" />
            <line :x1="x(mark.value)" :x2="mark.label" y1="6" y2="28" stroke="var(--outline)" />
            <text :x="mark.label" y="44">{{ fmt(mark.value) }}</text>
          </g>
          <g v-if="aim" stroke="var(--tertiary)">
            <line :x1="pad" :x2="x(row.aimLimit)" y1="62" y2="62" stroke-width="1" />
            <line v-if="row.aimStart <= row.aimStop" :x1="x(row.aimStart)" :x2="x(row.aimStop)" y1="62" y2="62" stroke-width="6" />
            <text :x="width / 2" y="86" stroke="none" fill="var(--tertiary)" font-size="13">
              {{ copy.aim }} {{ row.aimStart <= row.aimStop ? fmt(row.aimStart) + "–" + fmt(row.aimStop) : "—" }}
              · {{ copy.limit }} {{ fmt(row.aimLimit) }}
            </text>
          </g>
          <g v-if="distance <= maximum" stroke="var(--tertiary)" stroke-width="3">
            <line :x1="x(distance)" :x2="x(distance)" y1="-17" y2="17" />
            <circle :cx="x(distance)" cy="0" r="6" fill="var(--surface-lowest)" />
          </g>
        </g>
      </g>
      <g font-size="13" fill="var(--on-surface-variant)">
        <g
          v-for="(item, i) in legend" :key="item.label"
          :transform="`translate(${16 + (i % legendColumns) * (width - 32) / legendColumns} ${legendTop + 12 + Math.floor(i / legendColumns) * 24})`"
        >
          <circle v-if="item.marker" cx="11" r="4" fill="none" :stroke="item.color" :stroke-width="item.weight" />
          <line
            v-else x2="22" :stroke="item.color" :stroke-width="item.weight"
            :stroke-dasharray="item.dashed ? '5 4' : undefined"
          />
          <text x="32" y="4">{{ item.label }}</text>
        </g>
      </g>
    </svg>
  </section>
</template>

<style scoped>
.chart { padding: 22px 24px; }
header, .tools, .choices { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
header, .tools { justify-content: space-between; }
h2 { font-size: 20px; }
.tools { margin-top: 12px; gap: 14px; }
.control { display: grid; grid-template-columns: auto 1fr 106px; gap: 16px; align-items: center; margin: 18px 0; }
.control input { min-width: 0; width: 100%; }
input[type="range"] { accent-color: var(--primary); margin: 0; height: 40px; cursor: pointer; }
input[type="text"] { border: 1px solid var(--outline); background: var(--surface-lowest); border-radius: var(--shape-m); padding: 8px; text-align: center; }
svg { display: block; width: 100%; cursor: crosshair; touch-action: pan-y; user-select: none; }
@media (max-width: 650px) {
  .chart { padding: 16px; }
  .control { grid-template-columns: 1fr 98px; gap: 8px; }
  .control input[type="range"] { grid-column: 1 / -1; grid-row: 2; }
  .choices button { padding-inline: 12px; }
}
</style>
