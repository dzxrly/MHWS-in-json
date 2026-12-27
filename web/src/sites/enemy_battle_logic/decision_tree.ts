/* One interactive decision tree per monster: groups, BTable slots, branches. */
import * as engine from "./player_engine";
import { formatDecimalText } from "../../composables/numbers";
import type { MonsterMessage, MonsterTranslator } from "../../i18n";
import type { BattleGraph, BattleTable, Inputs, PlayerEntry, PlayerState, PlayerStep, PlayerView } from "./types";

const ns = "http://www.w3.org/2000/svg";
// Node widths follow their text per column; MIN_W/MAX_W bound a column.
const MIN_W = 168, MAX_W = 320, PAD = 14, GAP_X = 190, GAP_Y = 12, LABEL_W = 150, MAX_LINES = 5;
const INITIAL_BUDGET = 600, INITIAL_DEPTH = 10;
const badges: Partial<Record<TreeKind, MonsterMessage>> = {
  condition: "condition", weighted_random: "weightedRandom", action: "action",
  mutation: "mutation", unknown: "unknown", return: "return", loop: "loop", ref: "ref",
};
const checkBadges: Record<string, MonsterMessage> = { distance: "distance", angle: "angle", state: "state", phase: "state" };
const HANGING = /^[，。、；：！？）】》」』”’,.;:!?)\]]$/;

type TreeKind = PlayerStep["kind"] | "root" | "group" | "entry" | "ref";
type WrappedLines = string[] & { clipped?: boolean };
interface EntryGroup {
  key: string;
  name: string;
  entries: PlayerEntry[];
}
interface TreeNodeOptions {
  parent?: TreeNode;
  record?: PlayerStep;
  group?: EntryGroup;
  entry?: PlayerEntry;
  subtitle?: string;
  label?: string;
  role?: string;
  refKey?: string;
  uncertain?: boolean;
}
interface TreeNode extends TreeNodeOptions {
  uid: string;
  kind: TreeKind;
  title: string;
  children: TreeNode[] | null;
  expanded: boolean;
  compact: boolean;
  titleFont: { font: string; line: number };
  badge: string;
  natural: number;
  x: number;
  y: number;
  w: number;
  h: number;
  depth: number;
  lines: WrappedLines;
  subLines: WrappedLines;
}
interface DecisionTreeOptions {
  t: MonsterTranslator;
  graph: BattleGraph & { playerView: PlayerView };
  viewport: HTMLElement;
  canvas: SVGSVGElement;
  scene: SVGGElement;
  selection: HTMLElement;
  onStatus: (text: string) => void;
  onSelect: (hasSelection: boolean) => void;
}

function html<Tag extends keyof HTMLElementTagNameMap>(tag: Tag, text?: string, className?: string) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (className) e.className = className;
  return e;
}
function svg<Tag extends keyof SVGElementTagNameMap>(tag: Tag, attrs?: Record<string, string | number>, text?: string) {
  const e = document.createElementNS(ns, tag);
  for (const [key, value] of Object.entries(attrs || {})) e.setAttribute(key, String(value));
  if (text !== undefined) e.textContent = text;
  return e;
}

/**
 * Draw the tree of `graph.playerView` into `viewport` (holding `canvas` and
 * its `scene` group) and the selected node's details into `selection`.
 * `onStatus(text)` and `onSelect(hasSelection)` report back to the page.
 */
export function createDecisionTree({ t, graph, viewport, canvas, scene, selection, onStatus, onSelect }: DecisionTreeOptions) {
  const view = graph.playerView;
  const sources = new Map<string, { table: BattleTable; node: BattleTable["nodes"][number] }>();
  for (const table of graph.tables) for (const node of table.nodes) sources.set(`${table.tableGuid}/${node.id}`, { table, node });

  const fontFamily = getComputedStyle(viewport).getPropertyValue("--font").trim() || "sans-serif";
  const fonts = {
    title: { font: `13px ${fontFamily}`, line: 18 },
    group: { font: `650 14px ${fontFamily}`, line: 20 },
    root: { font: `650 16px ${fontFamily}`, line: 22 },
    sub: { font: `11px ${fontFamily}`, line: 15 },
    badge: { font: `600 11px ${fontFamily}`, line: 16 },
    label: { font: `12px ${fontFamily}`, line: 16 },
  };

  // Text is measured with the page font, so wrapping holds for any installed font.
  const drawingContext = document.createElement("canvas").getContext("2d");
  if (!drawingContext) throw new Error(t("cannotMeasure"));
  const context = drawingContext;
  const widths = new Map<string, number>();
  function measure(text: string, font: string) {
    const key = font + "\u0000" + text;
    let width = widths.get(key);
    if (width === undefined) { context.font = font; width = context.measureText(text).width; widths.set(key, width); }
    return width;
  }
  function natural(text: string | undefined, font: string) {
    return text ? Math.max(...String(text).split("\n").map(part => measure(part, font))) : 0;
  }
  // Prefer a camel-case hump or underscore when an identifier must be cut.
  function cut(word: string, font: string, max: number) {
    let end = 1;
    while (end < word.length && measure(word.slice(0, end + 1), font) <= max) end++;
    for (let i = end; i > end * .4; i--) if (/[a-z0-9][A-Z]|_[^_]/.test(word.slice(i - 1, i + 1))) return i;
    return end;
  }
  function wrap(text: string, font: string, max: number, limit = Infinity): WrappedLines {
    const lines: WrappedLines = [];
    for (const part of String(text).split("\n")) {
      let line = "";
      // Latin runs stay whole; CJK characters may break anywhere, and an
      // opening bracket stays with what follows it.
      for (let token of part.match(/[（【《「『“‘]*[!-~]+|\s+|[（【《「『“‘]*./gu) || []) {
        if (/^\s+$/.test(token)) { if (line) line += " "; continue; }
        if (measure(line + token, font) <= max || (line && HANGING.test(token))) { line += token; continue; }
        if (line.trim()) lines.push(line.trimEnd());
        while (measure(token, font) > max) {
          const at = cut(token, font, max);
          lines.push(token.slice(0, at)); token = token.slice(at);
        }
        line = token;
      }
      if (line.trim()) lines.push(line.trimEnd());
    }
    if (!lines.length) lines.push("");
    if (lines.length > limit) {
      lines.length = limit;
      let last = lines[limit - 1];
      while (last && measure(last + "…", font) > max) last = last.slice(0, -1);
      lines[limit - 1] = last + "…";
      lines.clipped = true;
    }
    return lines;
  }

  // ------------------------------------------------------------ tree model
  let uid = 0, root: TreeNode, shown = new Map<string, TreeNode>(), selected: TreeNode | null = null;
  const inputs: Inputs = {};
  const records = new Map<string, PlayerStep>();
  function stateKey(state: PlayerState) { return JSON.stringify([state.key, state.stack, state.afterAction, state.inputs, Object.entries(state.assumptions).sort()]); }
  function record(state: PlayerState) {
    const key = stateKey(state);
    let step = records.get(key);
    if (!step) {
      step = engine.step(view, { ...state, seen: [] }, t);
      records.set(key, step);
    }
    return { key, record: step };
  }
  function make(kind: TreeKind, title: string, extra: TreeNodeOptions = {}): TreeNode {
    const rec = extra.record;
    const compact = !!rec?.presentation?.compact;
    const node: TreeNode = {
      ...extra, uid: "n" + uid++, kind, title: formatDecimalText(title), children: null, expanded: false, compact,
      titleFont: fonts[kind === "root" ? "root" : kind === "group" ? "group" : "title"],
      badge: "", natural: 0, x: 0, y: 0, w: 0, h: 0, depth: 0, lines: [], subLines: [],
    };
    if (compact) node.title = formatDecimalText((rec?.kind === "condition" && rec.checks) || t("internal"));
    node.badge = badgeText(node);
    const text = node.compact
      ? natural(node.badge, fonts.badge.font)
      : Math.max(natural(node.title, node.titleFont.font), natural(node.subtitle, fonts.sub.font), natural(node.badge, fonts.badge.font));
    node.natural = Math.min(MAX_W, Math.max(MIN_W, Math.ceil(text) + PAD * 2 + 4));
    return node;
  }
  function badgeText(node: TreeNode) {
    if (node.compact) {
      // Only unsettled checks reach the tree; name what they read.
      const subject = node.title.length > 22 ? node.title.slice(0, 21) + "…" : node.title;
      return t("unverified") + " · " + subject;
    }
    if (node.kind === "root") return "";
    if (node.kind === "group") return t("group");
    if (node.kind === "entry") return t(node.entry?.relation === "unknown" ? "localBranch" : "behaviorTable");
    if (node.kind === "condition") {
      const category = node.record?.presentation?.category;
      return t((category && checkBadges[category]) || "condition");
    }
    return t(badges[node.kind] ?? "process");
  }
  // Wrap at the column width chosen by place(); height follows the line count.
  function measureNode(node: TreeNode, width: number) {
    node.w = width;
    const inner = width - PAD * 2 - 4;
    node.lines = node.compact ? [] : wrap(node.title, node.titleFont.font, inner, MAX_LINES);
    node.subLines = node.subtitle && !node.compact ? wrap(node.subtitle, fonts.sub.font, inner, 3) : [];
    node.h = node.compact ? 30
      : 10 + (node.badge ? fonts.badge.line + 2 : 2) + node.lines.length * node.titleFont.line
        + (node.subLines.length ? 3 + node.subLines.length * fonts.sub.line : 0) + 10;
  }
  function recordNode(state: PlayerState, label: string, parent: TreeNode, extra: TreeNodeOptions = {}) {
    const { key, record: rec } = record(state);
    const kind = rec.kind;
    if (shown.has(key)) {
      return make("ref", rec.presentation?.title || rec.title, { label, parent, refKey: key, record: rec, ...extra });
    }
    // Actions without a reviewed explanation are titled by their ActionID class.
    const subtitle = kind !== "action" ? undefined : rec.nameStatus === "unresolved" ? t("noActionName") : rec.technicalName;
    const node = make(kind, rec.presentation?.title || rec.title, { label, parent, record: rec, subtitle, ...extra });
    shown.set(key, node);
    return node;
  }
  // Internal checks stay as small nodes: folding them would multiply edges
  // for every unresolved check, while a node per check keeps growth linear.
  function project(rec: PlayerStep, parent: TreeNode) {
    return rec.children.map(child => {
      const { record: target } = record(child.state);
      let label = formatDecimalText(child.label);
      if (target.via?.some(n => n.kind === "mutation")) label += "\n" + t("afterUpdate");
      return recordNode(child.state, label, parent, { role: child.role || (child.slot ? "random" : "next") });
    });
  }
  function requestedBy(entry: PlayerEntry) {
    const names = entry.requestedBy || [];
    if (!names.length) return entry.relation === "unknown" ? t("unknownEntry") : "";
    return t("requestedBy", names.slice(0, 2).join(t("listSeparator")) + (names.length > 2 ? t("additionalStates", names.length) : ""));
  }
  function children(node: TreeNode): TreeNode[] {
    if (node.children) return node.children;
    if (node.kind === "root") node.children = groups.map(g => make("group", g.name, { parent: node, group: g, subtitle: t("tableCount", g.entries.length) }));
    // The badge and subtitle already say "local branch, entry unverified".
    else if (node.kind === "group" && node.group) node.children = node.group.entries.map(entry => make("entry", entry.label, { parent: node, entry, subtitle: requestedBy(entry) }));
    else if (node.kind === "entry" && node.entry) node.children = [recordNode(engine.initial(view, node.entry, inputs), t("start"), node)];
    else if (node.record && node.kind !== "ref") node.children = project(node.record, node);
    else node.children = [];
    return node.children;
  }
  function expandable(node: TreeNode) {
    if (node.kind === "ref") return false;
    if (node.children) return node.children.length > 0;
    if (["root", "group", "entry"].includes(node.kind)) return true;
    return !!node.record?.children.length;
  }

  const groupOrder: EntryGroup[] = [];
  for (const entry of view.entries) {
    const key = entry.groupKey ?? (entry.relation === "unknown" ? "unattached" : "other");
    let group = groupOrder.find(g => g.key === key);
    if (!group) { group = { key, name: entry.group ?? t("behaviorTable"), entries: [] }; groupOrder.push(group); }
    group.entries.push(entry);
  }
  const groups = groupOrder.sort((a, b) => rank(a) - rank(b));
  function rank(group: EntryGroup) {
    if (group.key === "player") return 0;
    if (group.key === "monster") return 1;
    if (group.key === "unattached") return 3;
    return 2;
  }

  function build() {
    uid = 0; shown = new Map(); records.clear(); selected = null;
    selection.replaceChildren();
    selection.className = "selection";
    onSelect(false);
    root = make("root", graph.enemyName || graph.enemyId, { subtitle: t("tableEntries", view.entries.length) });
    root.expanded = true;
    let budget = INITIAL_BUDGET;
    for (const group of children(root)) {
      if (group.group?.key !== "player") continue;
      group.expanded = true;
      for (const entry of children(group)) {
        if (entry.entry?.slot !== "COMBAT") continue;
        // Open the ordinary-combat selection breadth-first until actions.
        const queue = [{ node: entry, depth: 0 }];
        while (queue.length && budget > 0) {
          const next = queue.shift();
          if (!next) break;
          const { node, depth } = next;
          if (!expandable(node) || depth >= INITIAL_DEPTH) continue;
          node.expanded = true;
          for (const child of children(node)) {
            budget--;
            if (child.kind !== "action" && child.kind !== "ref") queue.push({ node: child, depth: depth + (child.compact ? 0 : 1) });
          }
        }
      }
    }
  }

  // ------------------------------------------------------------ layout
  let layout: TreeNode[] = [], extent = { w: 0, h: 0 };
  function place() {
    layout = [];
    // Every visible node in a column shares the widest natural width there.
    const columns: number[] = [];
    (function collect(node: TreeNode, depth: number) {
      node.depth = depth;
      columns[depth] = Math.max(columns[depth] || 0, node.natural);
      if (node.expanded) for (const child of children(node)) collect(child, depth + 1);
    })(root, 0);
    const lefts = [0];
    for (let i = 1; i < columns.length; i++) lefts[i] = lefts[i - 1] + columns[i - 1] + GAP_X;
    let cursor = 0;
    const bottoms: number[] = [];
    function visit(node: TreeNode, depth: number) {
      measureNode(node, columns[depth]);
      node.x = lefts[depth];
      const kids = node.expanded ? children(node) : [];
      if (!kids.length) {
        node.y = Math.max(cursor, bottoms[depth] ?? -Infinity);
        cursor = node.y + node.h + GAP_Y;
      } else {
        for (const child of kids) visit(child, depth + 1);
        // Outline layout: a parent sits level with its first branch, so a
        // large subtree never pushes its siblings' links far apart.
        node.y = kids[0].y + kids[0].h / 2 - node.h / 2;
        const floor = bottoms[depth] ?? -Infinity;
        if (node.y < floor) {
          const delta = floor - node.y;
          shift(node, delta); cursor += delta;
        }
      }
      bottoms[depth] = node.y + node.h + GAP_Y;
      layout.push(node);
    }
    function shift(node: TreeNode, delta: number) {
      node.y += delta;
      if (node.expanded) for (const child of children(node)) shift(child, delta);
      bottoms[node.depth] = Math.max(bottoms[node.depth] ?? -Infinity, node.y + node.h + GAP_Y);
    }
    visit(root, 0);
    extent = { w: Math.max(...layout.map(n => n.x + n.w)), h: Math.max(...layout.map(n => n.y + n.h)) };
  }

  // ------------------------------------------------------------ rendering
  let transform = { x: 24, y: 24, scale: .8 };
  function apply() { scene.setAttribute("transform", `translate(${transform.x} ${transform.y}) scale(${transform.scale})`); }
  function draw() {
    place();
    scene.replaceChildren();
    const edges = svg("g"), nodes = svg("g");
    scene.append(edges, nodes);
    for (const node of layout) {
      if (!node.parent) continue;
      const p = node.parent, x1 = p.x + p.w + 10, y1 = p.y + p.h / 2, x2 = node.x, y2 = node.y + node.h / 2, mid = x1 + 22;
      const group = svg("g", { class: `pt-edge ${node.role || ""} ${node.uncertain ? "uncertain" : ""}` });
      const bend = Math.min(10, Math.abs(y2 - y1) / 2), down = y2 >= y1 ? 1 : -1;
      group.append(svg("path", { d: y2 === y1 ? `M${x1},${y1} H${x2 - 6}` : `M${x1},${y1} H${mid - bend} Q${mid},${y1} ${mid},${y1 + bend * down} V${y2 - bend * down} Q${mid},${y2} ${mid + bend},${y2} H${x2 - 6}` }));
      if (node.label) {
        const line = fonts.label.line, lines = wrap(node.label, fonts.label.font, LABEL_W, 3);
        const text = svg("text", { x: x2 - 10, y: y2 - (lines.length - 1) * line / 2 - 4 });
        lines.forEach((part, i) => text.append(svg("tspan", { x: x2 - 10, dy: i ? line : 0 }, part)));
        if (lines.clipped) text.append(svg("title", {}, node.label));
        group.append(text);
      }
      edges.append(group);
    }
    for (const node of layout) nodes.append(drawNode(node));
    onStatus(t("nodeCount", layout.length));
    viewport.dataset.ready = "true"; viewport.dataset.nodes = String(layout.length);
    apply();
  }
  function drawNode(node: TreeNode) {
    const kind = node.compact ? "compact" : node.kind;
    const g = svg("g", { class: `pt-node k-${kind}` + (node === selected ? " selected" : "") + (matches.includes(node) && matches[matchIndex] === node ? " match" : ""), transform: `translate(${node.x} ${node.y})`, tabindex: "0", role: "button", "aria-label": node.title, "data-uid": node.uid, "data-kind": node.kind });
    g.append(svg("rect", { class: "box", width: node.w, height: node.h, rx: 12 }));
    if (node.kind !== "root") g.append(svg("rect", { class: "stripe", x: 0, y: 8, width: 4, height: Math.max(0, node.h - 16), rx: 2 }));
    let y = 10;
    if (node.badge) {
      g.append(svg("text", { x: PAD, y: y + 11, class: "badge" }, node.badge));
      y += fonts.badge.line + 2;
    } else y += 2;
    if (node.lines.length && node.lines[0]) {
      const line = node.titleFont.line, text = svg("text", { x: PAD, y: y + line * .72, class: "title" });
      node.lines.forEach((part, i) => text.append(svg("tspan", { x: PAD, dy: i ? line : 0 }, part)));
      g.append(text);
      y += node.lines.length * line;
    }
    if (node.subLines.length) {
      const line = fonts.sub.line, text = svg("text", { x: PAD, y: y + 3 + line * .72, class: "sub" });
      node.subLines.forEach((part, i) => text.append(svg("tspan", { x: PAD, dy: i ? line : 0 }, part)));
      g.append(text);
    }
    if (node.compact || node.lines.clipped || node.subLines.clipped) g.append(svg("title", {}, [node.title, node.subtitle].filter(Boolean).join("\n")));
    if (expandable(node)) {
      const buttonLabel = t(node.expanded ? "collapseBranch" : "expandBranch");
      const control = svg("g", { class: "pt-toggle", transform: `translate(${node.w} ${node.h / 2})`, role: "button", "aria-label": buttonLabel });
      control.append(svg("circle", { r: 11 }), svg("text", { y: 4.5 }, node.expanded ? "−" : "+"));
      control.addEventListener("click", event => { event.stopPropagation(); toggle(node); });
      g.append(control);
    }
    g.addEventListener("click", () => select(node));
    g.addEventListener("dblclick", event => { event.stopPropagation(); toggle(node); });
    g.addEventListener("keydown", event => { if (event.key === "Enter") select(node); if (event.key === " ") { event.preventDefault(); toggle(node); } });
    return g;
  }
  function toggle(node: TreeNode) {
    if (!expandable(node)) return;
    const before = { x: node.x, y: node.y };
    node.expanded = !node.expanded;
    draw();
    // Keep the toggled node under the pointer.
    transform.x += (before.x - node.x) * transform.scale; transform.y += (before.y - node.y) * transform.scale; apply();
  }

  // ------------------------------------------------------------ details
  function path(node: TreeNode) {
    const items: TreeNode[] = [];
    for (let n: TreeNode | undefined = node; n; n = n.parent) items.unshift(n);
    return items;
  }
  function select(node: TreeNode) {
    selected = node;
    scene.querySelectorAll<SVGGElement>(".pt-node").forEach(e => e.classList.toggle("selected", e.dataset.uid === node.uid));
    selection.className = "selection k-" + (node.compact ? "compact" : node.kind);
    selection.replaceChildren();
    if (node.badge) selection.append(html("div", node.badge, "kind"));
    selection.append(html("h3", node.title));
    if (node.subtitle) selection.append(html("p", node.subtitle, "sub"));
    const rec = node.record;
    const note = (text: string) => selection.append(html("p", text, "note"));
    if (node.kind === "entry" && node.entry?.note) note(node.entry.note);
    if (node.kind === "ref" && node.refKey !== undefined) {
      const refKey = node.refKey;
      const button = html("button", t("firstExpansion"), "tonal-button");
      button.type = "button";
      button.onclick = () => { const target = shown.get(refKey); if (target) { reveal(target); focus(target); select(target); } };
      note(t("checkReference"));
      selection.append(button);
    }
    if (rec) {
      if (rec.kind === "action" && rec.nameStatus === "unresolved") note(t("actionNameHelp"));
      if (rec.presentation?.compact) note(t("compactCheck"));
      if (rec.kind === "condition" && !rec.presentation?.compact && rec.checks) {
        note(rec.checks);
        if (rec.truth === null) note(t("missingSceneInputs"));
      }
      const checks = (rec.via || []).filter(n => n.kind === "check");
      if (checks.length) {
        const passed = html("details"), list = html("ul");
        passed.append(html("summary", t("passedChecks", checks.length)), list);
        for (const check of checks) list.append(html("li", t("checkResult", formatDecimalText(check.title), t(check.truth ? "yes" : "no"))));
        selection.append(passed);
      }
      if (rec.afterAction) note(t("reevaluate"));
      if (rec.kind === "weighted_random") note(t("weightHelp"));
    }
    const steps = path(node).slice(1).map(n => n.label ? `${n.label.split("\n")[0]} → ${n.title}` : n.title);
    if (steps.length > 1) {
      const route = html("details"), list = html("ol");
      route.append(html("summary", t("path", steps.length)), list);
      for (const step of steps) list.append(html("li", step));
      selection.append(route);
    }
    if (rec) {
      const details = html("details"), summary = html("summary", t("raw"));
      details.append(summary);
      details.addEventListener("toggle", () => {
        if (!details.open || details.querySelector("pre")) return;
        const refs = [...new Set([...(rec.via || []).map(n => n.sourceRef), rec.sourceRef])];
        details.append(html("pre", JSON.stringify({ path: refs.map(ref => ({ ref, node: sources.get(ref)?.node, evidence: sources.get(ref)?.table.evidence })) }, null, 2)));
      });
      selection.append(details);
    }
    onSelect(true);
  }
  function reveal(node: TreeNode) {
    for (let n = node.parent; n; n = n.parent) n.expanded = true;
    draw();
  }
  function focus(node: TreeNode, scale = Math.max(transform.scale, 1)) {
    transform = { scale, x: viewport.clientWidth * (viewport.clientWidth < 600 ? .06 : .35) - node.x * scale, y: viewport.clientHeight * .45 - (node.y + node.h / 2) * scale };
    apply();
  }

  // ------------------------------------------------------------ search
  let matches: TreeNode[] = [], matchIndex = -1, lastQuery = "";
  function search(text: string) {
    const query = text.trim();
    if (!query) return;
    if (query !== lastQuery) {
      lastQuery = query; matches = []; matchIndex = -1;
      // Breadth-first over the lazily built tree, opening branches as needed.
      const queue = [root]; let visited = 0;
      while (queue.length && visited < 6000) {
        const node = queue.shift();
        if (!node) break;
        visited++;
        const checks = node.record?.kind === "condition" ? node.record.checks : undefined;
        if (node !== root && [node.title, node.label, node.subtitle, checks].some(value => (value || "").toLowerCase().includes(query.toLowerCase()))) matches.push(node);
        if (expandable(node) && node.kind !== "ref") for (const child of children(node)) queue.push(child);
      }
    }
    if (!matches.length) { onStatus(t("noMatch", query)); return; }
    matchIndex = (matchIndex + 1) % matches.length;
    const node = matches[matchIndex];
    reveal(node); focus(node); select(node);
    onStatus(t("match", matchIndex + 1, matches.length));
  }

  // ------------------------------------------------------------ toolbar & gestures
  function fit() {
    const scale = Math.min((viewport.clientWidth - 40) / extent.w, (viewport.clientHeight - 40) / extent.h, .9);
    transform = { x: 20, y: 20, scale: Math.max(scale, .05) }; apply();
  }
  function zoom(factor: number, x = viewport.clientWidth / 2, y = viewport.clientHeight / 2) {
    const scale = Math.max(.03, Math.min(2.5, transform.scale * factor));
    transform.x = x - (x - transform.x) * scale / transform.scale; transform.y = y - (y - transform.y) * scale / transform.scale; transform.scale = scale; apply();
  }
  // Scenario inputs: `index` picks one of the field's options, null is "any".
  function setInput(key: string, index: number | null) {
    const option = index === null ? undefined : view.inputs?.[key]?.options?.[index];
    if (option) inputs[key] = option.value;
    else if (key in view.scenario.inputs) inputs[key] = null;
    else delete inputs[key];
    matches = []; lastQuery = "";
    build(); draw(); fit();
  }
  function expandLevel() {
    const frontier = layout.filter(n => !n.expanded && expandable(n) && n.kind !== "action");
    for (const node of frontier.slice(0, 120)) node.expanded = true;
    draw();
  }
  function collapseAll() { for (const node of layout) if (node !== root) node.expanded = false; draw(); fit(); }
  function exportSvg() {
    const clone = canvas.cloneNode(true) as SVGSVGElement;
    clone.querySelector("g")?.setAttribute("transform", "translate(20 60)");
    clone.setAttribute("viewBox", `0 0 ${extent.w + 60} ${extent.h + 100}`);
    clone.setAttribute("width", String(extent.w + 60)); clone.setAttribute("height", String(extent.h + 100));
    clone.prepend(svg("text", { x: 20, y: 30, "font-size": "18", fill: "currentColor", "font-family": fontFamily }, t("svgTitle", graph.enemyName || graph.enemyId)));
    // Carry the colour tokens (resolved for the current theme) and the tree
    // rules into the standalone file.
    const tokens = getComputedStyle(viewport);
    const variables = ["--font", "--canvas", "--node", "--group", "--on-surface", "--on-surface-variant", "--outline", "--outline-variant", "--surface", "--primary", "--on-primary", "--edge", "--edge-false", "--edge-resume", "--match", ...Object.keys(badges).map(k => `--k-${k}`), "--k-entry", "--k-flow"];
    const rootRule = `svg { ${variables.map(v => `${v}: ${tokens.getPropertyValue(v)};`).join(" ")} background: var(--canvas); color: var(--on-surface); }`;
    const style = [...document.styleSheets].flatMap(sheet => { try { return [...sheet.cssRules].map(r => r.cssText).filter(t => /\.pt-|\.k-/.test(t)); } catch { return []; } }).join("\n");
    clone.prepend(svg("style", {}, rootRule + "\n" + style));
    const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml;charset=utf-8" }));
    const link = html("a"); link.href = url; link.download = graph.enemyId + ".tree.svg"; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  let drag: { x: number; y: number; tx: number; ty: number } | null = null;
  viewport.addEventListener("pointerdown", event => {
    if (event.target instanceof Element && event.target.closest(".pt-node")) return;
    drag = { x: event.clientX, y: event.clientY, tx: transform.x, ty: transform.y };
    viewport.setPointerCapture(event.pointerId); viewport.classList.add("dragging");
  });
  viewport.addEventListener("pointermove", event => { if (drag) { transform.x = drag.tx + event.clientX - drag.x; transform.y = drag.ty + event.clientY - drag.y; apply(); } });
  viewport.addEventListener("pointerup", () => { drag = null; viewport.classList.remove("dragging"); });
  viewport.addEventListener("wheel", event => {
    event.preventDefault();
    const rect = viewport.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.12 : 1 / 1.12, event.clientX - rect.left, event.clientY - rect.top);
  }, { passive: false });

  build(); draw();
  const combat = layout.find(n => n.kind === "entry" && n.entry?.slot === "COMBAT");
  if (combat) { focus(combat, 1); select(combat); } else fit();

  return { search, expandLevel, collapseAll, fit, zoom, setInput, exportSvg };
}
