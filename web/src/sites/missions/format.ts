import type { MissionMonster } from "./catalog";
import type { Translator } from "../../i18n";
import { formatNumber } from "../../composables/numbers";

export const number = (value: number | null | undefined) => value == null ? "—" : formatNumber(value);
export const rate = (value: number | null | undefined) => value == null ? "—" : `×${formatNumber(value)}`;

export function targetName(target: MissionMonster, t: Translator<"missions">) {
  const name = target.roleName || target.name;
  const label = !target.roleName && target.formName != null ? target.formName
    : target.state === "NORMAL" ? t("temperedTarget", { name })
    : target.state === "KING" ? t("archTemperedTarget", { name }) : name;
  return label + (target.count > 1 ? ` ×${target.count}` : "");
}

export function starLabel(rank: string, level: number): string {
  return rank === "master" ? `M★ ${level - 10}` : `★ ${level}`;
}
