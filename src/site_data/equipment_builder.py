"""Shared equipment, skill thresholds and localized names for the set builder."""

import json
from pathlib import Path

from config import GAME_VERSION, SUPPORT_FILES, WEAPON_TYPES
from src.database.equipment.specs import SHEETS
from src.shared.amulets import PATHS, load_amulet_catalog
from src.shared.equipment import WEAPON_ID_COLUMNS
from src.shared.source.repository import SourceRepository
from src.shared.text.catalog import TextSource

from .locales import SITE_LANGUAGES

OUTPUT_NAME = "equipment_builder/data.json"
INDEX_NAME = "equipment_builder/index.json"
EQUIP = "STM/GameDesign/Common/Equip"
SLOT_TYPES = {"ACC_TYPE_00": "weapon", "ACC_TYPE_01": "armor"}


def _rare(value):
    return int(value.removeprefix("RARE")) + 1


def _grants(row):
    return [
        {"id": skill, "level": level}
        for skill, level in zip(
            row["Skill"],
            row["SkillLevel"],
            strict=True,
        )
        if skill != "NONE" and level
    ]


def _slots(*, row, kind, boosted_positions=0):
    # ArmorUtil.getSlotLevelArray1121199 boosts original positions, including
    # NONE (level zero). Capped slots never pass their boost to another slot.
    slots = []
    for index, value in enumerate(row["SlotLevel"]):
        level = 0 if value == "NONE" else int(value.removeprefix("Lv"))
        if index < boosted_positions and level < 3:
            level += 1
        if level:
            slots.append({"type": kind, "level": level})
    return slots


def _weapons(*, repository, text_source, names):
    # The three Em0078 creation types point to distinct weapon IDs, even
    # when their localized names match. Ordinary Artian weapons are separate.
    create_types = repository.table(
        relative_path="STM/GameDesign/Facility/ArtianCreateTypeData.user.3.json"
    )
    paths = dict(SHEETS)
    weapons = []
    for kind in WEAPON_TYPES:
        column = WEAPON_ID_COLUMNS[kind]
        artian_ids = {row[column] for row in create_types}
        for row in repository.table(relative_path=paths[f"Wp_{kind}"]):
            # The raw tables include unused weapons with only rejected names.
            if not any(
                text_source.text(
                    key=row["Name"],
                    language_id=language_id,
                )
                for language_id in SITE_LANGUAGES.values()
            ):
                continue
            weapon_id = row[column]
            names[weapon_id] = row["Name"]
            weapon = {
                "id": weapon_id,
                "type": kind,
                "rare": _rare(value=row["Rare"]),
                "slots": _slots(
                    row=row,
                    kind="weapon",
                ),
                "skills": _grants(row=row),
            }
            if row["Defense"]:
                weapon["defense"] = row["Defense"]
            if weapon_id in artian_ids:
                weapon["artian"] = True
            weapons.append(weapon)
    return weapons


def _defense_bonuses(*, repository):
    # ArmorLevelInfo.setupLevelTable425309 and EquipUtil.getArmorDefPow1183761:
    # all story gates open, Lv1 has no bonus. Only recipe series unlock special levels.
    upgrades = repository.table(relative_path=f"{EQUIP}/ArmorUpgradeData.user.3.json")
    upgrades.sort(key=lambda row: row["MaxLevel"])
    bonuses = {}
    for special in (False, True):
        levels = {}
        for row in upgrades:
            if row["IsSpecialUpgrade"] and not special:
                continue
            rare = row["Rare"]
            previous = levels.get(
                rare,
                1,
            )
            gain = (row["MaxLevel"] - previous) * row["DefUpValue"]
            bonuses[rare, special] = (
                bonuses.get(
                    (rare, special),
                    0,
                )
                + gain
            )
            levels[rare] = row["MaxLevel"]
    return bonuses


def _armor(*, repository, names):
    bonuses = _defense_bonuses(repository=repository)
    recipes = {
        row["SeriesId"]
        for row in repository.table(
            relative_path=f"{EQUIP}/ArmorUpgradeRecipeData.user.3.json"
        )
    }
    series = {
        row["Series"]: row
        for row in repository.table(relative_path=SUPPORT_FILES["armor_series"])
    }
    armor = []
    for row in repository.table(relative_path=SUPPORT_FILES["armor"]):
        if row["Series"] == "ID_000":  # Five unequipped parts.
            continue
        group = series[row["Series"]]
        special = row["Series"] in recipes
        rare = _rare(value=group["Rare"])
        armor_id = f"armor:{row['DataValue']}"
        names[armor_id] = row["Name"]
        piece = {
            "id": armor_id,
            "part": row["PartsType"],
            "series": row["Series"],
            "rare": rare,
            "defense": row["Defense"],
            "upgradedDefense": row["Defense"] + bonuses[group["Rare"], special],
            "resistance": row["Resistance"],
            "slots": _slots(
                row=row,
                kind="armor",
            ),
            "skills": _grants(row=row),
        }
        if special and rare in (5, 6):
            upgraded = _slots(
                row=row,
                kind="armor",
                boosted_positions=3 if rare == 5 else 2,
            )
            if upgraded != piece["slots"]:
                piece["upgradedSlots"] = upgraded
        if group["IsOneSet"]:
            piece["oneSet"] = True
        armor.append(piece)
    return armor


def _charms(*, repository, names):
    catalog = load_amulet_catalog(load=repository.table)
    pools = {}
    for row in catalog.skill_lot:
        pools.setdefault(
            str(row["SkillPt"]),
            [],
        ).append({"id": row["SkillType"], "level": row["SkillLv"]})

    # AmuletJudgeUtil.lotSkill502207/lotSkillWithSeed502208 exclude duplicate
    # skill IDs. Match the skill and slot points together as one complete row.
    patterns = {}
    random_types = {row["AmuletType"] for row in catalog.pt_table}
    for row in catalog.pt_table:
        kind = row["AmuletType"]
        if kind not in catalog.amulet_types:
            continue
        info = catalog.amulet_types[kind]
        names[kind] = info.name_guid
        points = tuple(
            pt for key in ("SkillPt_01", "SkillPt_02", "SkillPt_03") if (pt := row[key])
        )
        slots = catalog.slots[row["SlotPt"]]
        patterns[kind, points, row["SlotPt"]] = {
            "id": kind,
            "rare": _rare(value=info.rare),
            "pools": points,
            "slots": [
                {"type": slot_type, "level": level}
                for slot_type, key in (
                    ("weapon", "weaponSlot"),
                    ("armor", "equipmentSlot"),
                )
                for level in slots[key]
                if level
            ],
        }

    charms = []
    for row in repository.table(relative_path=PATHS["amulet"]):
        if row["AmuletType"] in random_types:
            continue
        charm_id = f"charm:{row['DataId']}"
        names[charm_id] = row["Name"]
        charms.append(
            {
                "id": charm_id,
                "rare": _rare(value=row["Rare"]),
                "slots": [],
                "skills": _grants(row=row),
            }
        )
    return charms, pools, list(patterns.values())


def _decorations(*, repository, names):
    decorations = []
    for row in repository.table(relative_path=f"{EQUIP}/AccessoryData.user.3.json"):
        names[row["AccessoryId"]] = row["Name"]
        decorations.append(
            {
                "id": row["AccessoryId"],
                "type": SLOT_TYPES[row["AccessoryType"]],
                "level": int(row["SlotLevelAcc"].removeprefix("Lv")),
                "skills": _grants(row=row),
            }
        )
    return decorations


def _skills(*, repository, names, used):
    levels = {}
    for row in repository.table(relative_path=f"{EQUIP}/SkillData.user.3.json"):
        if row["SkillLv"] > 0:
            levels.setdefault(
                row["skillId"],
                [],
            ).append(row["SkillLv"])
    skills = []
    for row in repository.table(relative_path=SUPPORT_FILES["skill_common"]):
        skill_id = row["skillId"]
        if skill_id in used:
            names[skill_id] = row["skillName"]
            skills.append(
                {
                    "id": skill_id,
                    "category": row["skillCategory"],
                    "levels": sorted(levels[skill_id]),
                }
            )
    if missing := used.difference(names):
        raise ValueError(f"Missing SkillCommonData for {sorted(missing)}")
    return skills


def _write(*, path, data):
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    path.write_text(
        data=json.dumps(
            obj=data,
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )


def export_equipment_builder(
    *, output_dir: Path, repository: SourceRepository, text_source: TextSource
) -> None:
    names = {}
    weapons = _weapons(
        repository=repository,
        text_source=text_source,
        names=names,
    )
    armor = _armor(
        repository=repository,
        names=names,
    )
    charms, pools, patterns = _charms(
        repository=repository,
        names=names,
    )
    decorations = _decorations(
        repository=repository,
        names=names,
    )
    # SkillCommonData classifies GroupSkillId as SERIES and SeriesSkillId as GROUP.
    artian = [
        [row["GroupSkillId"], row["SeriesSkillId"]]
        for row in repository.table(
            relative_path=f"{EQUIP}/ArtianSkillGroupData.user.3.json"
        )
    ]
    used = {
        grant["id"]
        for pieces in (weapons, armor, charms, decorations)
        for piece in pieces
        for grant in piece["skills"]
    }
    used.update(grant["id"] for pool in pools.values() for grant in pool)
    used.update(skill for pair in artian for skill in pair)
    skills = _skills(
        repository=repository,
        names=names,
        used=used,
    )
    _write(
        path=output_dir / OUTPUT_NAME,
        data={
            "gameVersion": GAME_VERSION,
            "skills": skills,
            "weapons": weapons,
            "armor": armor,
            "charms": charms,
            "decorations": decorations,
            "pools": pools,
            "patterns": patterns,
            "artian": artian,
        },
    )
    for locale, language_id in SITE_LANGUAGES.items():
        text = text_source.build(lang_id=language_id)
        _write(
            path=output_dir / locale / INDEX_NAME,
            data={
                "names": {key: text.guid_text[guid] for key, guid in names.items()},
                "weaponTypes": {
                    kind: text.name_text[f"RefEquipment_0001_{index:03d}"]
                    for index, kind in enumerate(WEAPON_TYPES)
                },
            },
        )
