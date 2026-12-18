export interface Grant {
  id: string;
  level: number;
}

export interface Slot {
  type: "weapon" | "armor";
  level: number;
}

export interface Skill {
  id: string;
  category: "WEAPON" | "EQUIP" | "SERIES" | "GROUP";
  levels: number[];
}

export interface Piece {
  id: string;
  rare: number;
  slots: Slot[];
  skills: Grant[];
  defense?: number;
  offPool?: true;
}

export interface Weapon extends Piece {
  type: string;
  artian?: boolean;
}

export type Part = "HELM" | "BODY" | "ARM" | "WAIST" | "LEG";

export interface Armor extends Piece {
  part: Part;
  series: string;
  defense: number;
  resistance: number[];
  oneSet?: boolean;
  upgradedSlots?: Slot[];
  upgradedDefense?: number;
}

export interface Decoration {
  id: string;
  type: Slot["type"];
  level: number;
  skills: Grant[];
}

export interface Pattern {
  id: string;
  rare: number;
  pools: number[];
  slots: Slot[];
}

export interface Data {
  gameVersion: string;
  skills: Skill[];
  weapons: Weapon[];
  armor: Armor[];
  charms: Piece[];
  decorations: Decoration[];
  pools: Record<string, Grant[]>;
  patterns: Pattern[];
  artian: [string, string][];
}

export interface Labels {
  names: Record<string, string>;
  weaponTypes: Record<string, string>;
}

export interface Query {
  targets: Grant[];
  weapon: Piece;
  mode: "all" | "owned" | "fixed" | "none";
  owned: Piece[];
  ownedFixed: string[];
  selected: string[];
  inventory: Record<string, number>;
  locks: Partial<Record<Part, string>>;
  excluded: string[];
  minRare: number;
  maxRare: number;
  upgrade: boolean;
  minDefense: number;
  minResistance: number[];
  reserve: Slot[];
  limit: number;
  engine: "auto" | "cpu" | "gpu";
}

export interface Build {
  armor: string[];
  charm: Piece | null;
  source: "owned" | "theory" | "fixed" | "none";
  placements: { piece: number; slot: number; id: string }[];
  skills: Grant[];
  free: Slot[];
  defense: number;
  resistance: number[];
}

export type SearchEvent =
  | { type: "results"; builds: Build[] }
  | { type: "progress"; checked: number; engine: "cpu" | "gpu"; fallback?: boolean }
  | { type: "done"; checked: number; limited: boolean }
  | { type: "error"; message: string };
