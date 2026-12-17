import bowgunAmmo from "./sites/bowgun_ammo";
import enemyBattleLogic from "./sites/enemy_battle_logic";
import equipmentBuilder from "./sites/equipment_builder";
import skillDetails from "./sites/skill_details";
import missions from "./sites/missions";
import weaponActions from "./sites/weapon_actions";
import type { SiteDefinition } from "./site_types";

// Every information site lives under its own route. To add one, create
// sites/<id>/index.ts (title, card text, routes) and list it here; its JSON
// comes from src/site_data and is read from /data/<id>/.
export const sites: SiteDefinition[] = [missions, enemyBattleLogic, skillDetails, equipmentBuilder, weaponActions, bowgunAmmo];
