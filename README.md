<div align="center">

# MHWS-in-json

[日本語](docs/README.ja.md) | English | [繁體中文](docs/README.zh-Hant.md) | [简体中文](docs/README.zh-Hans.md)

</div>

> [!IMPORTANT]
> Need the database from Monster Hunter Wilds: Ascendance? See https://github.com/dzxrly/MHWS-in-json/blob/MHWAOBT/README.md.

Converts the bundled MHWS JSON data into Excel workbooks and release archives. The JSON layout follows [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) and [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json).

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## Website

[Open the website](https://mhws-info.eggtargaryen.com/)

- **Quest Information**: Filter or search quests by category, star level, and tempered form, sorted from highest to lowest star level in every list. Each quest page shows target HP rolls, combat multipliers by state and party size, and rewards.
- **Monster Battle Logic**: Covers 34 large monsters, each variant with its own page. Features a decision tree filtered by distance, angle, and state (with search and SVG export), plus a raw flowchart and action name reference. Normal combat action selection is separated from local entries whose upstream scheduling is not yet verified. Special-response checks cover situations such as specific rope-hanging/swinging actions, navigation checks near the target, or being separated by a specific combat area boundary; follow-up actions follow each monster's own table. When position references fail or scene information is insufficient, the check stays unknown and keeps both branches.
- **Skill Effects**: Inspect each skill's effect values, calculations, and activation conditions by level, with category filters and keyword search. Each skill page includes applicable situations and code evidence.
- **Weapon Motion Values**: Covers all 14 weapon types and ammo, with weapon switching and move search. Lists each hit's motion value, fixed element and value (“—” means no fixed element), fixed damage, stun, element, status, and part break multipliers, fixed status type and raw value (`0` is kept; “—” means unspecified, distinct from status multipliers and actual proc chance or damage), and hit conditions. Both single-hit and multi-hit moves use a full-width sticky group header.
- **Bowgun Ammo**: Compares default single-hit physical motion values and multipliers between Heavy Bowgun and Light Bowgun by ammo type (motion values are not actual damage dealt), with attack bonuses on hit listed separately. The raw hit table also shows fixed status type and raw value (`0` is kept; “—” means unspecified, distinct from multipliers and actual proc chance or damage). The distance chart lets you adjust Ballistics levels and hit distance, distinguishing the actual optimal range from reticle indicators.
- **Auto Equipment Builder** finds sets that meet your minimum skill levels and lets you filter long weapon and skill lists by keyword. By default it searches the full legal talisman pool, assumes unlimited decorations, and returns up to 200 sets, with an adjustable result limit. You can adjust your decoration stock and add crafted or custom random talismans to My talismans. When adding a random talisman, options automatically filter to valid combinations of slots, skills, and levels, while checking “Allow off-pool combinations” lets you save off-pool talismans. Off-pool talismans are only included when checked in “My talismans only” mode, and your browser saves your settings locally.

## Run

```powershell
python -m pip install -r requirements.txt
python main.py
```

Set paths and languages in the root [config.py](config.py). `GAME_VERSION` identifies the reviewed game build used in skill notes. `VERSION` controls release archive names. The script takes no command-line arguments and writes to `output/`. A failed export keeps the previous output. Run tests with `python -B -m tests`.

## Code layout

```text
main.py, config.py           # Entry point and settings
MHWS-in-json/                # Source JSON
src/
  database/                  # Database workbooks
  processed_data/            # Processed workbooks and JSON; monster battle models
  shared/                    # Source data, text, RCOL, Excel, and logging utilities
  pipeline/                  # Export, validation, packaging, and publication
  site_data/                 # Multilingual website export; generated data/ is committed
sdk/                         # Offline SDK that reads the game files
  enemy_logic_exporter/      # Monster battle logic
    shared/  data/  monster/ #   shared code, rules and evidence, one module per monster
  skill_effect_exporter/     # Skill effect values
    shared/  skills/         #   native emulation and workflow, one module per skill
  action_map_exporter/       # ActionMap v2
web/                         # Vue + TypeScript website built with Vite
tests/
```

After a data change, regenerate the static JSON with `python -m src.site_data`. The exporter resolves localized game text and writes each language's module data to `src/site_data/data/<locale>/<module>/`, served at `/data/<locale>/<module>/`. The larger monster graph files are shared across languages under `enemy_battle_logic/<enemyId>/` in the same data directory. Shared rules for the equipment builder go to `equipment_builder/data.json` and localized names to `<locale>/equipment_builder/index.json` in the same data directory. The test suite compares the committed JSON to a fresh export. Run `npm --prefix web ci` followed by `npm --prefix web run build` to type-check and build the website independently with Node.js 22.12 or later.

The build writes prerendered pages in multiple languages, `sitemap.xml` and `robots.txt` to `web/dist/`. Localized pages include canonical links and links to their language equivalents. For a different hosting domain, set `SITE_ORIGIN` to its origin, such as `https://example.com`, before building. Set `MHWS_SITE_PREVIEW=1` to generate crawler restrictions for a preview deployment. Research preview exports enable those restrictions automatically.

## Release archives

Maintainers publish both the database archives and the website from the same commit. To publish, open **Actions → Publish database and website → Run workflow** and select `main`. `stage_only` defaults to `false`; when set to `true`, the website is still deployed, while the database archives and `release.json` are kept only as an Actions artifact for 3 days.

`DATABASE_<language>_<version>.zip` contains the database workbooks for one language:

```text
AmuletCollection.xlsx
EquipCollection.xlsx
EquipRecipeCollection.xlsx
FullText.xlsx
ItemDataCollection.xlsx
MissionData.xlsx
SkillCollection.xlsx
WeaponActionValues.xlsx
```

`PROCESSED_DATA_<version>.zip` contains the processed data in Simplified Chinese:

```text
Bowgun_Custom.xlsx
EnemyActionNames.xlsx
HeavyBowgun.xlsx
LightBowgun.xlsx
SkillDetails.xlsx
amulet_pool.json
enemy_battle_logic.json
graphic_preset.xlsx
skill_details.json
skill_pool.json
```

`enemy_battle_logic.json` and `skill_details.json` contain the full processed monster battle logic and skill-effect data, respectively. The multilingual website JSON is generated separately with `python -m src.site_data`.

`MHWS-in-json_<version>.zip` contains the source JSON, packaged separately from the workbooks. `_Fixed` IDs in `Enums_Internal.json` can be negative, so use their original values when matching records in the resource tables.

## Project tools

The offline `sdk/` tools read the game files and publish static JSON. `python -m sdk` opens the extraction menu and shows the separate commands for building the website data and skill workbook. Its features:

- Monster battle logic (`sdk.enemy_logic_exporter`) extracts monster battle logic into the graph JSON behind the battle pages. The 34 models in `src/processed_data/enemy_battle_logic/models` keep unresolved branches marked.
- Skill effects (`sdk.skill_effect_exporter`) finds the native functions that use each skill, evaluates them per level, and writes the skill effect link JSON behind `SkillDetails.xlsx`.
- Weapon action mapping (`sdk.action_map_exporter`) builds `MHWS-in-json/ActionMap.json` from matching dumps and converted JSON, for the action names in `WeaponActionValues.xlsx`.

The SDK needs the game EXE dumped from memory (e.g. `MonsterHunterWilds_dump.exe`) and the REFramework `il2cpp_dump.json`, which you provide; it records no game version. Setup (`sdk/setup_env.ps1`) and usage: [SDK guide](sdk/README.md). Rebuilding the website or the workbooks does not need the SDK.

## Data notes

- `SkillDetails.xlsx`: each row is one effect of a skill at one level, with its value, what it applies to, how it is calculated, when it applies, and its unit. Values assume only that skill is equipped; a value that depends on the situation gets one row per situation. The “技能” overview sheet keeps mapping source IDs, links entries with an explicit target in “映射技能” (marked “见映射技能”), and marks entries tied only through resource references as “仅资源关联”.
- `MissionData.xlsx`: one row per quest clear condition. `SoloHealth` lists the possible initial solo maximum HP values, counting quest difficulty, random health grades, and Legendary modifiers.
- `WeaponActionValues.xlsx` needs `MHWS-in-json/ActionMap.json`. Rebuild it with `python -m sdk.action_map_exporter extract` from the same game build, or point `MHWS_ACTION_MAP_PATH` at another file. Mappings follow actual playback and trigger stages and keep shared hit records, conditions, and evidence levels. Weak lexical matches are not published as actions. `MappingNameSource` identifies where the displayed name comes from, and `MappingConfidence` describes the evidence level linking the relation to its hit record. `MappingCondition` lists verified conditions such as slash direction, weapon mode or stage, track conditions (charge level, whether the second hit of True Charged Slash is enhanced, whether the Corrupted Mantle is active), and each projectile's trigger conditions. Conditions inside one `shell_path` must all apply together, while multiple `shell_path` entries are alternative paths. Do not treat conditionally gated attacks as guaranteed simultaneous hits. Unknown or unmatched entries remain blank.
- `graphic_preset.xlsx`: the standalone `StreamingMeshLimit` sheet keeps rows in source order, including duplicate thresholds and `0`.
