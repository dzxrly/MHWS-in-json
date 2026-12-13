import type { Locale, MonsterMessage, MonsterTranslator } from "../../i18n";
import type { BattleText, BattleTree, FlowDiagram, FlowEdge, MonsterSummary, PlayerNode } from "./types";

export function monsterDisplayName(monster: MonsterSummary): string {
  return monster.logicStatus === "missing" ? `${monster.enemyName} (${monster.enemyId})` : monster.enemyName;
}

const edgeMessages: Record<string, MonsterMessage> = {
  true: "yes", false: "no", next: "next", fallback: "emptyPool",
  call: "call", dispatch: "switchRequest",
};

function nodePhrase(text: BattleText, id: number | undefined): string | undefined {
  return id === undefined ? undefined : text.nodePhrases[id];
}

export function localizeBattleTree(tree: BattleTree, text: BattleText): BattleTree {
  const { playerView: view, actionNameCatalog: catalog } = tree;
  const phrase = (source: string | undefined) => source && (text.phrases[source] ?? source);
  const playerView = view && {
    ...view,
    entries: view.entries.map(entry => ({ ...entry, ...text.entries[entry.id] })),
    inputs: Object.fromEntries(Object.entries(view.inputs ?? {}).map(([id, field]) => {
      const input = text.inputs[id];
      return [id, input ? {
        ...field, label: input.label, hint: input.hint,
        options: field.options?.map((option, index) => ({ ...option, label: input.options[index] ?? option.label })),
      } : field];
    })),
    nodes: !Object.keys(text.phrases).length && !Object.keys(text.nodes).length ? view.nodes : Object.fromEntries(Object.entries(view.nodes).map(([id, node]): [string, PlayerNode] => {
      const { presentation } = node;
      const source = text.nodes[id];
      const title = nodePhrase(text, source?.title) ?? phrase(node.title) ?? node.title;
      const localized = {
        ...node,
        title,
        presentation: presentation && {
          ...presentation, title: nodePhrase(text, source?.presentationTitle) ?? (presentation.title === node.title ? title : phrase(presentation.title)),
          trueLabel: nodePhrase(text, source?.trueLabel) ?? phrase(presentation.trueLabel),
          falseLabel: nodePhrase(text, source?.falseLabel) ?? phrase(presentation.falseLabel),
        },
      } as PlayerNode;
      if (localized.kind === "condition" && node.kind === "condition") localized.checks = phrase(node.checks);
      if (localized.kind === "action" && node.kind === "action") localized.technicalName = phrase(node.technicalName);
      return [id, localized];
    })),
  };
  return {
    ...tree,
    enemyName: text.enemyName,
    playerView,
    actionNameCatalog: catalog && { ...catalog, boundary: phrase(catalog.boundary) ?? catalog.boundary },
  };
}

export function localizeFlow(diagram: FlowDiagram, text: BattleText, locale: Locale, t: MonsterTranslator): FlowDiagram {
  if (locale === "zh-hans") {
    const details = Object.fromEntries(Object.entries(diagram.details).map(([id, detail]) => [id, { ...detail }]));
    return { ...diagram, details };
  }
  const phrase = (source: string) => text.phrases[source] ?? source;
  const names = new Map(diagram.layout.children.map(group => [group.id, phrase(group.title)]));
  const nodeKinds = new Map<string, string>();
  const children = diagram.layout.children.map(group => ({
    ...group,
    title: names.get(group.id) ?? group.id,
    children: group.children.map(node => {
      nodeKinds.set(node.id, node.kind);
      return {
        ...node,
        title: nodePhrase(text, text.nodes[node.id]?.technicalTitle) ?? phrase(node.title),
        subtitle: phrase(node.subtitle),
      };
    }),
  }));
  function localizeEdge(edge: FlowEdge): FlowEdge {
    let label: string | undefined;
    if (edge.role === "random") {
      const weight = (edge.text ?? edge.labels?.[0]?.text)?.match(/-?\d+(?:\.\d+)?$/u);
      label = weight ? t("weight", weight[0]) : t("weightedRandom");
    } else if (edge.role === "resume") {
      label = t(nodeKinds.get(edge.sources[0]) === "call" ? "returnFromTable" : "afterAction");
    } else if (edgeMessages[edge.role]) {
      label = t(edgeMessages[edge.role]);
    }
    if (!label) return edge;
    return {
      ...edge, text: label,
      labels: edge.labels?.map(item => ({ ...item, text: label, width: Math.max(26, label.length * (locale === "en" ? 8 : 13)) })),
    };
  }
  return {
    ...diagram,
    layout: { ...diagram.layout, children, edges: diagram.layout.edges.map(localizeEdge) },
    details: Object.fromEntries(Object.entries(diagram.details).map(([id, detail]) => [
      id, { ...detail, table: names.get(detail.tableGuid) ?? detail.table },
    ])),
    entryPoints: diagram.entryPoints.map(point => ({
      ...point, name: point.name && phrase(point.name),
    })),
  };
}
