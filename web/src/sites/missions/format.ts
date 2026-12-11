import type { MissionListTarget } from "./catalog";
import type { Translator } from "../../i18n";
import { formatNumber } from "../../composables/numbers";

export const number = (value: number | null | undefined) => value == null ? "—" : formatNumber(value);
export const rate = (value: number | null | undefined) => value == null ? "—" : `×${formatNumber(value)}`;

export function targetName(target: MissionListTarget, t: Translator<"missions">) {
  const name = target.formName ?? (target.state === "NONE" ? target.name
    : t(target.state === "NORMAL" ? "temperedTarget" : "archTemperedTarget", { name: target.name }));
  return name + (target.count > 1 ? ` ×${target.count}` : "");
}

export function starLabel(rank: string, level: number): string {
  return rank === "master" ? `M★ ${level - 10}` : `★ ${level}`;
}
