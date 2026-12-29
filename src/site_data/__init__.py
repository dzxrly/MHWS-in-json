"""JSON read by the website; the only interface between src and web/.

The web app imports nothing from src or sdk and runs no Python. It reads the
committed folder src/site_data/data:

  site.json                                  schema version and preview flag
  bowgun_ammo/data.json                      shared ammo hits and shot parameters
  <locale>/bowgun_ammo/index.json            localized ammo and action names
  equipment_builder/data.json               equipment, slots and skill thresholds
  <locale>/equipment_builder/index.json      localized equipment and skill names
  enemy_battle_logic/index.json              shared model index
  enemy_battle_logic/<enemyId>/tree.json     shared decision tree
  enemy_battle_logic/<enemyId>/tables.json   behaviour table nodes (raw data)
  enemy_battle_logic/<enemyId>/flow.json     technical flow chart
  <locale>/enemy_battle_logic/index.json     localized monster list
  <locale>/enemy_battle_logic/<id>/text.json localized graph text
  <locale>/skill_details/skills.json         skill effect values and meanings
  <locale>/missions/index.json               categorized quest summaries
  missions/hitzones.json                     quest-selected monster hitzones
  <locale>/missions/hitzone_text.json        part names and hitzone conditions
  <locale>/missions/quests/<questId>.json    full parameters of one quest
  <locale>/weapon_actions/actions.json       weapon actions in workbook order

Regenerate it offline with ``python -m src.site_data`` when the source data
changes. The release's PROCESSED_DATA bundles the battle logic and skill
details separately in enemy_battle_logic.json and skill_details.json.
"""

import json
from pathlib import Path
import shutil

from src.processed_data.enemy_battle_logic.definitions import (
    EXPECTED_ENEMY_IDS,
    MODEL_DIR,
)

from . import (
    bowgun_ammo,
    bowgun_text,
    enemy_battle_logic,
    equipment_builder,
    missions,
    skill_details,
    weapon_actions,
)
from .locales import SITE_LANGUAGES

DEFAULT_DIR = Path(__file__).with_name("data")
RELEASE_NAMES = ("enemy_battle_logic.json", "skill_details.json")
SITE_NAME = "site.json"


def output_names(data_dir=DEFAULT_DIR):
    """Release file set, for the full 34-monster data."""
    names = [
        SITE_NAME,
        missions.HITZONE_NAME,
        bowgun_ammo.OUTPUT_NAME,
        equipment_builder.OUTPUT_NAME,
        enemy_battle_logic.INDEX_NAME,
        *(
            name
            for enemy_id in EXPECTED_ENEMY_IDS
            for name in enemy_battle_logic.page_names(enemy_id=enemy_id)
        ),
    ]
    mission_index = json.loads(
        s=(Path(data_dir) / "zh-hans" / missions.INDEX_NAME).read_text(
            encoding="utf-8"
        ),
    )
    for locale in SITE_LANGUAGES:
        names.extend(
            [
                f"{locale}/{skill_details.OUTPUT_NAME}",
                f"{locale}/{weapon_actions.OUTPUT_NAME}",
                f"{locale}/{bowgun_text.OUTPUT_NAME}",
                f"{locale}/{equipment_builder.INDEX_NAME}",
                f"{locale}/{missions.INDEX_NAME}",
                f"{locale}/{missions.TEXT_NAME}",
                *(
                    f"{locale}/{missions.quest_file_name(quest_id=quest['id'])}"
                    for quest in mission_index["quests"]
                ),
                enemy_battle_logic.localized_index_name(locale=locale),
                *(
                    enemy_battle_logic.localized_text_name(
                        locale=locale,
                        enemy_id=enemy_id,
                    )
                    for enemy_id in EXPECTED_ENEMY_IDS
                ),
            ]
        )
    return tuple(names)


def export_site_data(
    output_dir,
    repository,
    text_source,
    *,
    models_dir=MODEL_DIR,
    template_path=None,
    preview=False,
):
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()):
        # Only replace a folder this step wrote, never an arbitrary one.
        if not (output_dir / SITE_NAME).is_file():
            raise ValueError(f"输出目录不是网站数据目录，拒绝覆盖：{output_dir}")
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    equipment_builder.export_equipment_builder(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
    )
    skill_details.export_skill_locales(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
    )
    missions.export_mission_locales(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
    )
    catalog = weapon_actions.load_catalog(repository=repository)
    weapon_actions.export_weapon_locales(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
        catalog=catalog,
    )
    bowgun_ammo.export_bowgun_ammo(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
        catalog=catalog,
    )
    enemy_battle_logic.export_battle_data(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
        models_dir=models_dir,
        template_path=template_path,
        research_preview=preview,
    )
    index = json.loads(
        s=(output_dir / enemy_battle_logic.INDEX_NAME).read_text(encoding="utf-8")
    )
    # Only content-derived fields: the committed data must not change between
    # runs. The web build adds its own date and commit.
    site = {"schemaVersion": 1, "preview": not index["releaseReady"]}
    (output_dir / SITE_NAME).write_text(
        json.dumps(site, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return site


def export_release_files(output_dir, repository, text_source):
    """The release's PROCESSED_DATA carries the complete data as two single
    files, not the website's split copies."""
    output_dir = Path(output_dir)
    enemy_battle_logic.export_battle_release(path=output_dir / RELEASE_NAMES[0])
    skill_details.export_skill_data(
        output_dir=output_dir,
        repository=repository,
        text_source=text_source,
        name=RELEASE_NAMES[1],
    )
    return [output_dir / name for name in RELEASE_NAMES]
