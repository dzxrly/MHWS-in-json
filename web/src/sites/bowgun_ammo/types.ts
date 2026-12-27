export type Weapon = "heavy" | "light";
export const modes = ["motion", "rapid", "variable", "rapidLast"] as const;
export type Mode = (typeof modes)[number];

export interface AmmoName {
  id: string;
  name: string;
}

export interface AmmoIndex {
  labels: Record<string, string>;
  ammo: AmmoName[];
}

export interface ShotRange {
  start: number;
  end: number;
  limit: number;
  rates: [number, number, number];
  skill: [number, number, number][];
}

export interface Gun {
  motion: number;
  lv: number[];
  range?: ShotRange;
  custom?: number[];
  rapid?: number;
  variable?: number;
  rapidLast?: number;
  attr?: number;
  rapidAttr?: number;
  variableAttr?: number;
  rapidLastAttr?: number;
}

export interface Hit {
  request: number;
  stage: "impact" | "blast" | "child" | "slash" | "pierce" | "pellet" | "heal" | "status";
  attack: number;
  fixed: number;
  element?: number;
  elementRate: number;
  fixedStatus?: { type: string; value: number };
  statusRate: number;
  stun: number;
  heavy?: Gun;
  light?: Gun;
  level?: number;
}

export interface Ammo {
  id: string;
  group: "physical" | "element" | "special" | "status" | "support";
  levels: number[];
  hits: Hit[];
  lightLevels: number[];
  rapidLevels: number[];
}

export interface AmmoData {
  aimRate: number;
  ammo: Ammo[];
}
