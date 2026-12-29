interface StateRates {
  speed: number;
  physical: number[];
  element: number[];
  slash: number;
  shot: number;
}

export interface CombatParty {
  players: number;
  hp: number;
  health: { hp: number; probability: number }[];
  parts: number;
  scaling: { attack: number; parts: number; damage: number };
  states: { normal: StateRates; angry?: StateRates; angrySuper?: StateRates; tired?: StateRates };
}

export type CombatState = keyof CombatParty["states"];
interface AttackGrade {
  grade: number;
  probability: number;
  rate: number;
}
export interface CombatAction {
  name: string;
  speed: Partial<Record<CombatState, number>>;
  attack: number;
  speedRate: number;
  motionOverrides: Partial<Record<"angry" | "tired", number>>;
}
interface StateFactors {
  motion: number;
  attack: number;
  formPhysical: number;
  formElement: number;
  speciesPhysical?: number;
  received: number;
}
export interface TargetCombat {
  factors?: {
    form: "NONE" | "NORMAL" | "KING";
    hard: boolean;
    rankKey: "low" | "high" | "master";
    rewardRank: number;
    formSpeed: number;
    formParts: number;
    questAttack: number;
    questParts: number;
    questSlash: number;
    questShot: number;
    states: Partial<Record<CombatState, StateFactors>>;
  };
  speedBounds?: [number, number];
  actions?: CombatAction[];
  phases?: Record<string, number>;
  sizes?: [number, number];
  shells?: { id: number; name: string; attack: number; ignoreAction: boolean; sources?: { name: string; attack: number }[] }[];
  damageConditions?: { name: string; physical: number; element: number }[];
  incomingConditions?: { name: string; slash: number; shot: number }[];
  grades: [AttackGrade, ...AttackGrade[]];
  parties: [CombatParty, ...CombatParty[]];
}

export interface MissionMonster {
  id: string | null;
  name: string;
  formName?: string;
  roleName?: string;
  icon: number | null;
  state: string;
  count: number;
}

export interface MissionTarget extends MissionMonster {
  state: "NONE" | "NORMAL" | "KING";
  hitzoneId?: string;
  objective: string;
  spawn: string;
  combat: TargetCombat | null;
}

interface RewardItem {
  name: string;
  quantity: number;
}
export interface MissionReward extends RewardItem {
  group: string;
  probability: number;
}
interface RankReward {
  rank: "A" | "B" | "C";
  money: number;
  points: number;
  hrPoints: number;
  items: RewardItem[];
}
export interface Mission {
  id: string;
  name: string;
  client: string;
  description: string;
  category: string;
  categoryKey: string;
  type: string;
  rank: string;
  rankKey: "low" | "high" | "master";
  stars: number;
  hr: number;
  mr: number;
  maxPlayers: number;
  timeLimit: number;
  faints: number;
  money: number;
  points: number;
  hrPoints: number;
  stage: string;
  prerequisite: string;
  targets: MissionTarget[];
  subBosses?: (MissionMonster & { id: string; hitzoneId: string })[];
  rewards: MissionReward[];
  rewardSlots: { count: number; probability: number }[];
  rankRewards: RankReward[];
}
export interface MissionListTarget extends MissionMonster {
  state: "NONE" | "NORMAL" | "KING";
  soloHp?: number[];
}

export interface MissionListItem {
  id: string;
  name: string;
  category: string;
  categoryKey: string;
  type: string;
  rank: string;
  rankKey: "low" | "high" | "master";
  stars: number;
  hr: number;
  mr: number;
  stage: string;
  targets: MissionListTarget[];
}

export interface MissionListCatalog {
  categories: { key: string; label: string }[];
  quests: MissionListItem[];
}

export const MISSION_INDEX_PATH = "missions/index.json";

export function missionFilePath(questId: string): string {
  return `missions/quests/${questId}.json`;
}
