<div align="center">

# MHWA-in-json

[日本語](docs/README.ja.md) | English | [繁體中文](docs/README.zh-Hant.md) | [简体中文](docs/README.zh-Hans.md)

</div>

Converts the bundled JSON data from the Monster Hunter Wilds: Ascendance open beta into Excel workbooks and release archives. The JSON layout follows [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) and [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json).

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## Website

[Open the website](https://mhwa-info.eggtargaryen.com/)

- **Quest Information**: Filter or search quests by category, star level, and tempered form, sorted from highest to lowest star level in every list. Each quest page shows target HP rolls, combat multipliers by state and party size, and rewards. Master Rank quests display M★ levels. View part hitzones by combat state for large monsters in a quest, including wounds, weak points, and hidden parts. “Compare default hitzones” is shown only when values differ.
- **Monster Battle Logic** provides decision trees for 5 large monsters, with separate pages for variants. Filter by distance, angle, or state, search the tree, export it as SVG, or view the raw flowchart and action names. Local entries whose attachment point has not yet been confirmed are marked as pending verification. Entries inferred from battle music in the open beta retain their `DUMMY` or `EM` IDs and show when battle logic is unavailable. Unnamed entries also show the ID from the music key. Guardian names follow the base game's naming convention. The check for whether the target hunter requires special handling evaluates the primary target, rope hanging or swinging actions, navigation queries, and special area conditions. A true result enables that state, missing scene information keeps both branches, and the monster's own branches determine what follows.
- **Skill Effects**: Inspect each skill's effect values, calculations, and activation conditions by level, with category filters and keyword search. Each skill page includes applicable situations and code evidence. If a skill name is missing or rejected in the official text, the skill ID is shown, and rejected descriptions are omitted; `FullText.xlsx` retains rejected text.
- **Weapon Motion Values**: Covers all 14 weapon types and ammo, with weapon switching and move search. Uses the static action mapping to show applicable conditions and frame ranges per judgment path (distinguishing projectile trigger frames from hit frames, with explicit unknown conditions), along with each hit's source action value (`_Attack`), fixed element and value (“—” means no fixed element), fixed status type and raw value (0 differs from unset “—”; not a trigger chance or total damage), fixed damage, stun, element, status, and part break multipliers. Boost flags and gauge gain are shown for each hit, with a separate table of conditional modifiers for the weapon. Actions with a single hit record also display a group heading.
- **Bowgun Ammo**: Compares single-hit physical motion values and multipliers between Heavy Bowgun and Light Bowgun by ammo type (not actual damage dealt), with flat attack bonuses on hit listed separately, and includes fixed status type and raw value (0 differs from unset “—”; not a trigger chance or total damage). The 1D distance chart lets you switch Ballistics levels and inspect a target hit distance, distinguishing actual hit range judgment from reticle indicators.

## Run

```powershell
python -m pip install -r requirements.txt
python main.py
```

Set paths and languages in the root [config.py](config.py). `GAME_VERSION` identifies the reviewed game build used in skill notes. `VERSION` controls release archive names. The script takes no command-line arguments and writes to `output/`. A failed export keeps the previous output. Run tests with `python -B -m tests`.

## Code layout

```text
main.py, config.py           # Entry point and settings
MHWA_OBT-in-json/                # Source JSON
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

After a data change, regenerate the static JSON with `python -m src.site_data`. The exporter resolves localized game text and writes each language's module data to `src/site_data/data/<locale>/<module>/`, served at `/data/<locale>/<module>/`. The larger monster graph files are shared across languages under `enemy_battle_logic/<enemyId>/` in the same data directory. The test suite compares the committed JSON to a fresh export. Run `npm --prefix web ci` followed by `npm --prefix web run build` to type-check and build the website independently (CI uses Node.js 26; matching it is recommended).

The build writes prerendered pages in multiple languages, `sitemap.xml` and `robots.txt` to `web/dist/`. Localized pages include canonical links and links to their language equivalents. For a different hosting domain, set `SITE_ORIGIN` to its origin, such as `https://example.com`, before building. Set `MHWS_SITE_PREVIEW=1` to generate crawler restrictions for a preview deployment. Research preview exports enable those restrictions automatically.

## Release archives

Maintainers publish both the database archives and the website from the same commit. To publish, open **Actions → Publish database and website → Run workflow** and select `MHWAOBT` to publish a standalone `mhwa-obt-*` prerelease.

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

`MHWA_OBT-in-json_<version>.zip` contains the source JSON, packaged separately from the workbooks. `_Fixed` IDs in `Enums_Internal.json` can be negative, so use their original values when matching records in the resource tables.

## Project tools

The offline `sdk/` tools read the game files and publish static JSON. `python -m sdk` opens the extraction menu and shows the separate commands for building the website data and skill workbook. Its features:

- Monster battle logic (`sdk.enemy_logic_exporter`) extracts monster battle logic into the graph JSON behind the battle pages. The 5 models in `src/processed_data/enemy_battle_logic/models` keep unresolved branches marked.
- Skill effects (`sdk.skill_effect_exporter`) finds the native functions that use each skill, evaluates them per level, and writes the skill effect link JSON behind `SkillDetails.xlsx`.
- Weapon action mapping (`sdk.action_map_exporter`) reads the static JSON exports (including re-exported OBT MOTLIST JSON) and same-build dumps via the existing entry point and writes only `MHWA_OBT-in-json/ActionMap.json` for `WeaponActionValues.xlsx` and the website.

The SDK needs the game EXE dumped from memory (e.g. `MonsterHunterWilds_dump.exe`) and the REFramework `il2cpp_dump.json`, which you provide; it records no game version. Setup (`sdk/setup_env.ps1`) and usage: [SDK guide](sdk/README.md). Rebuilding the website or the workbooks does not need the SDK.

## Data notes

- `SkillDetails.xlsx`: each row is one effect of a skill at one level, with its value, what it applies to, how it is calculated, when it applies, and its unit. Values assume only that skill is equipped; a value that depends on the situation gets one row per situation. The Unlisted category includes skills referenced by native code but absent from the OBT skill tables. Probe levels 1–5 show the extracted values. The final level cap is unknown. Skills and effects without a verified name keep their native identifiers. `SkillDetails.xlsx` and the skills page also mark over-limit levels confirmed from native code, as current OBT tables provide no unlock configuration; when only a threshold is found, the maximum level is not established. Unobtained over-limit values show “Value hidden” while inapplicable slots remain blank, which is separate from probe levels for skills absent from the tables. In the `技能` sheet, `映射技能` (mapped skill) links directly to the target skill mapped in native code, distinct from `打开技能` (open skill) from the resource tables.
- `MissionData.xlsx`: one row per quest clear condition. `SoloHealth` lists the possible initial solo maximum HP values, counting quest difficulty, random health grades, and Legendary modifiers.
- `WeaponActionValues.xlsx` and the website read `MHWA_OBT-in-json/ActionMap.json`. Rebuild it with `python -m sdk.action_map_exporter extract` from same-build dumps and re-exported MOTLIST JSON, or point `MHWS_ACTION_MAP_PATH` at another file. Mappings follow actual playback and trigger stages and keep shared hit records, conditions, and evidence levels. Weak lexical matches are not published as actions. The `Animation Hit Paths` sheet puts each animation hit path on its own row, with `Source row` linking back to the weapon sheet. `requestSetID` and `_Attack` keep the original hit values, while `Hit start frame`, `Hit end frame`, and `Projectile trigger frame` occupy separate columns. Do not sum values across different paths of the same action directly. `MappingNameSource` identifies where the displayed name comes from, and `MappingConfidence` describes the evidence level linking the relation to its hit record. `MappingCondition` records verified conditions such as direction, mode or stage, animation hit paths, and each projectile's trigger conditions. Conditions inside one `shell_path` must all apply together, while multiple `shell_path` entries are alternative paths. Do not treat conditionally gated attacks as guaranteed simultaneous hits. Unknown or unmatched entries remain blank.
- `graphic_preset.xlsx`: `StreamingMeshLimit` is a separate sheet preserving source order with mesh quality, both minimum LOD limits, and VRAM down/up thresholds; presets are no longer matched by a single LOD.
