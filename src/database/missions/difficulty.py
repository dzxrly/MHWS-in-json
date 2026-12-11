"""Resolve quest targets to enemy layouts and difficulty/multiplayer rates."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from src.database.missions.health import (
    SoloHealthCalculator,
    display_solo_health,
    quest_rank,
)

RATE_FIELDS = (
    "_RewardRank",
    "_RewardGrade",
    "_Health",
    "_Attack",
    "_PartsVital",
    "_DamageSlashBlow",
    "_DamageShot",
)
STATUS_FIELDS = ("_DefaultLimit", "_AddAndMaxLimit")
REQUIRED_STATUSES = (
    "_Poison",
    "_Paralyze",
    "_Sleep",
    "_Stun",
    "_Exhaust",
    "_Explosion",
    "_Ride",
    "_SkillStabbing",
    "_SkillRyuki",
)
TRAILING_RATE_FIELDS = (
    "_ScarNormalAndTear",
    "_ScarRaw",
    "_DyingHpVitalRate",
    "_CaptureHpVitalRate",
)
SIZE_FIELDS = ("_IsUseRandomSize", "_FixedSize")
STATE_FIELDS = {
    "_Angry": ("_AngrySec", "_Limit", "_MotionRate", "_AttackRate", "_DamageRate"),
    "_Stamina": (
        "_TiredSec",
        "_MotionRate",
        "_DefaultStamina",
        "_RecovPer",
        "_RecovNormalPer",
        "_RecovTiredPer",
        "_RecovTrapMeatPer",
    ),
}
ZERO_GUID = "00000000-0000-0000-0000-000000000000"
ENUM_PREFIX = re.compile(r"^\[-?\d+\]\s*")
RATE_TYPE = "app.user_data.EmParamDifficulty2.cDifficultyRate"
MULTI_TYPE = "app.user_data.EmParamDifficulty2.cMultiRateTable"
COUNT_TYPE = "app.user_data.EmParamDifficulty2.cMultiRate"
STATUS_TYPE = "app.user_data.EmParamDifficulty2.cBadConditionRate"
LAYOUT_TYPE = "app.user_data.EnemyLayoutDataBossZako"
MAIN_TARGET_TYPE = "app.user_data.EnemyLayoutDataBossZako.cMainTarget"


@dataclass(frozen=True, slots=True)
class MissionColumn:
    key: str
    top: str
    bottom: str | None = None
    section: str = "mission"


@dataclass(frozen=True, slots=True)
class MissionDifficultySchema:
    statuses: tuple[str, ...]
    counts: tuple[int, ...]
    count_fields: tuple[str, ...]

    def columns(self) -> tuple[MissionColumn, ...]:
        columns = []
        for field in RATE_FIELDS:
            if field == "_Health":
                columns.append(
                    MissionColumn("SoloHealth", "SoloHealth", section="difficulty")
                )
            columns.append(MissionColumn(field, field, section="difficulty"))
        columns.extend(
            MissionColumn(
                key=field,
                top=field,
                section="difficulty",
            )
            for field in ("_DifficultyRankId", "_DifficultyRankId_MR", "_FieldLevel")
        )
        columns.extend(
            MissionColumn(
                key=f"{state}.{field}",
                top=state,
                bottom=field,
                section="status",
            )
            for state, fields in STATE_FIELDS.items()
            for field in fields
        )
        columns.extend(
            MissionColumn(f"{status}.{field}", status, field, "status")
            for status in self.statuses
            for field in STATUS_FIELDS
        )
        columns.extend(
            MissionColumn(field, field, section="difficulty")
            for field in TRAILING_RATE_FIELDS
        )
        columns.append(
            MissionColumn("_MultiTableId", "_MultiTableId", section="multiplayer")
        )
        columns.extend(
            MissionColumn(
                f"_Count={count}.{field}", f"_Count = {count}", field, "multiplayer"
            )
            for count in self.counts
            for field in self.count_fields
        )
        columns.extend(
            MissionColumn(field, field, section="size") for field in SIZE_FIELDS
        )
        return tuple(columns)


@dataclass(frozen=True, slots=True)
class MissionDifficultyCatalog:
    schema: MissionDifficultySchema
    targets: dict[tuple[str, int, int], dict[str, Any]]


def load_mission_difficulty(
    natives_dir: Path,
    quests: Iterable[tuple[Path, dict]],
    fixed_enemy_ids: dict[int, str],
) -> MissionDifficultyCatalog:
    source = (
        natives_dir
        / "STM/GameDesign/Enemy/CommonData/Data/EmCommonDifficulty2.user.3.json"
    )
    data = _typed(_read_json(source), "app.user_data.EmParamDifficulty2", source)
    rates = _guid_index(
        data=data,
        field="_DifficultyRateArray",
        item_type=RATE_TYPE,
        source=source,
    )
    multi_tables = _guid_index(
        data=data,
        field="_MultiRateTblArray",
        item_type=MULTI_TYPE,
        source=source,
    )
    solo_health = SoloHealthCalculator(natives_dir, data)
    # 1.42.0.3 draws HP and attack independently. Attack uses the second
    # rate row, with probabilities selected by the same target layout range.
    attack_rates = data["_RandomRateTblArray"][1][
        "app.user_data.EmParamDifficulty2.cRandomRateTable"
    ]
    attack_grades = [
        [
            (grade, probabilities[f"_Prob{suffix}"], attack_rates[f"_Value{suffix}"])
            for grade, suffix in enumerate(
                ("M3", "M2", "M1", "0", "P1", "P2", "P3"),
                start=-3,
            )
            if probabilities[f"_Prob{suffix}"] > 0
        ]
        for probabilities in solo_health.random_probabilities
    ]

    statuses = tuple(
        dict.fromkeys(
            key
            for rate in rates.values()
            for key, value in rate.items()
            if isinstance(value, dict) and STATUS_TYPE in value
        )
    )
    if not set(REQUIRED_STATUSES) <= set(statuses):
        raise ValueError(f"Missing required difficulty statuses in {source}")
    counts = tuple(
        sorted(
            {
                entry["_Count"]
                for table in multi_tables.values()
                for entry in _multi_entries(table, source)
            }
        )
    )
    count_fields = tuple(
        dict.fromkeys(
            key
            for table in multi_tables.values()
            for entry in _multi_entries(table, source)
            for key in entry
            if key != "_Count"
        )
    )
    schema = MissionDifficultySchema(statuses, counts, count_fields)

    targets: dict[tuple[str, int, int], dict[str, Any]] = {}
    for quest_source, quest in quests:
        mission_id = _symbol(quest["_MissionId"])
        rank = quest_rank(level=quest["_QuestLv"])
        max_players = _typed(
            data=quest["_OrderCondition"],
            item_type="app.user_data.QuestData.cOrderCondition",
            source=quest_source,
        )["_MaxPlayerNum"]
        main_targets = _main_targets_for_quest(natives_dir, quest_source)
        clears = quest["_ClearCondition"]
        clears = clears if isinstance(clears, list) else [clears]
        for clear_index, wrapped_clear in enumerate(clears):
            clear = _typed(
                wrapped_clear, "app.user_data.QuestData.cClearCondition", quest_source
            )
            target_type = _symbol(clear["_TargetType"])
            if target_type in ("ITEM", "EM_ZAKO_KILL") or not target_type.startswith(
                "EM_"
            ):
                continue
            for target_index, wrapped_target in enumerate(
                clear.get("_TargetInfoArray", [])
            ):
                target = _typed(
                    wrapped_target,
                    "app.user_data.QuestData.cClearCondition.cTargetInfo",
                    quest_source,
                )
                fixed_id = int(target["_TargetIDValue"]) & 0xFFFFFFFF
                enemy_id = fixed_enemy_ids.get(fixed_id)
                if enemy_id is None:
                    raise ValueError(
                        f"Unknown fixed enemy ID {fixed_id} in {quest_source}"
                    )
                key = (
                    enemy_id,
                    int(target["_EmTargetID"]),
                    _symbol(target["_RoleID"]),
                    _symbol(target["_LegendaryID"]),
                )
                matches = [
                    main for main in main_targets if _main_target_key(main) == key
                ]
                if len(matches) != 1:
                    raise ValueError(
                        f"Expected one layout main target for {mission_id} {key}; found {len(matches)}"
                    )
                main = matches[0]
                suffix = "_MR" if rank == 3 else ""
                rate_field = "_DifficultyRankId" + suffix
                rate_guid = _guid(
                    data=main,
                    field=rate_field,
                    wrapper_type="app.cEmParamGuid_Difficulty2_DifficultyRate" + suffix,
                )
                if rate_guid == ZERO_GUID:
                    targets[(mission_id, clear_index, target_index)] = {
                        "_FieldLevel": main["_FieldLevel"],
                        rate_field: rate_guid,
                    }
                    continue
                rate = rates.get(rate_guid)
                if rate is None:
                    raise ValueError(
                        f"Unknown difficulty rate {rate_guid} for {mission_id}"
                    )
                multi_guid = _guid(
                    rate, "_MultiTableId", "app.cEmParamGuid_Difficulty2_MultiRateTbl"
                )
                if multi_guid != ZERO_GUID and multi_guid not in multi_tables:
                    raise ValueError(
                        f"Unknown multiplayer table {multi_guid} for {mission_id}"
                    )
                multi = multi_tables.get(multi_guid)
                targets[(mission_id, clear_index, target_index)] = _flatten_target(
                    schema=schema,
                    main=main,
                    rate_guid=rate_guid,
                    rank=rank,
                    rate_field=rate_field,
                    rate=rate,
                    multi_guid=multi_guid,
                    multi=multi,
                    source=source,
                    health_calculator=solo_health,
                    max_players=max_players,
                    attack_grades=attack_grades[main["_DifficultyAdjustRange"]],
                )
    return MissionDifficultyCatalog(schema, targets)


def _flatten_target(
    schema: MissionDifficultySchema,
    main: dict,
    rate_guid: str,
    rank: int,
    rate_field: str,
    rate: dict,
    multi_guid: str,
    multi: dict | None,
    source: Path,
    health_calculator: SoloHealthCalculator,
    max_players: int,
    attack_grades: list[tuple[int, int, float]],
) -> dict[str, Any]:
    solo = health_calculator.distribution(
        main_target=main,
        difficulty_rate=rate,
        rank=rank,
    )
    health_by_players = {1: solo}
    values: dict[str, Any] = {
        rate_field: rate_guid,
        "_FieldLevel": main["_FieldLevel"],
        "_OptionTag": main["_OptionTag"]["app.EnemyDef.OptionTagHolder"]["Value"],
        "_MultiTableId": multi_guid,
        "SoloHealth": display_solo_health(distribution=solo),
        "healthByPlayers": health_by_players,
        "attackGrades": attack_grades,
        "randomSizeTable": (
            _guid(
                data=main,
                field="_RandomSizeTblId",
                wrapper_type="app.cEmParamGuid_RandomSize_RandomSizeTbl",
            )
            if main["_IsUseRandomSize"]
            else None
        ),
    }
    params = health_calculator.parameters(
        enemy_id=_symbol(main["_EmID"]),
        rank=rank,
    )
    for state, settings in (("_Angry", params.angry), ("_Stamina", params.stamina)):
        for field in STATE_FIELDS[state]:
            values[f"{state}.{field}"] = settings[field]
    for field in (*RATE_FIELDS, *TRAILING_RATE_FIELDS):
        value = rate[field]
        values[field] = _symbol(value) if field == "_RewardRank" else value
    for status in schema.statuses:
        if status not in rate:
            if status in REQUIRED_STATUSES:
                raise ValueError(
                    f"Missing {status} in difficulty rate {rate_guid}: {source}"
                )
            continue
        pair = _typed(rate[status], STATUS_TYPE, source)
        for field in STATUS_FIELDS:
            values[f"{status}.{field}"] = pair[field]
    if multi is not None:
        for entry in _multi_entries(multi, source):
            count = entry["_Count"]
            if 1 < count <= max_players:
                health_by_players[count] = (
                    solo
                    if entry["_Health"] == 1.0
                    else health_calculator.distribution(
                        main_target=main,
                        difficulty_rate=rate,
                        rank=rank,
                        multiplayer_rate=entry["_Health"],
                    )
                )
            for field in schema.count_fields:
                if field in entry:
                    values[f"_Count={entry['_Count']}.{field}"] = entry[field]
    for field in SIZE_FIELDS:
        values[field] = main[field]
    return values


def _main_targets_for_quest(natives_dir: Path, quest_source: Path) -> list[dict]:
    mission_dir = (
        quest_source.parent.parent
        if quest_source.parent.name == "_Quest"
        else quest_source.parent
    )
    ms_source = mission_dir / quest_source.name.replace(
        "_QuestData.user.3.json", "_MsData.user.3.json"
    )
    if ms_source.exists():
        mission = _typed(_read_json(ms_source), "app.user_data.MissionData", ms_source)
        groups = mission["_EnemySetDataList"]
        use_index = int(mission["_QuestUseIndex"])
        if not 0 <= use_index < len(groups):
            raise ValueError(f"Invalid _QuestUseIndex {use_index} in {ms_source}")
        selected = _typed(
            groups[use_index], "app.user_data.MissionData.EmSetDataListParts", ms_source
        )
        layout_sources = []
        for part in selected["_EmSetDataList"]:
            em_set = _typed(part, "app.user_data.MissionData.EmSetDataParts", ms_source)
            layout_ref = em_set["_EmSet_BossZako"].get(LAYOUT_TYPE, {})
            path = layout_ref.get("path")
            if path:
                relative = path + ".3.json"
                layout_sources.append(natives_dir / "STM" / relative)
    else:
        # StreamQuestData may have an empty _EmSet_BossZako reference. Its
        # same-stem layout is the available source for target difficulty.
        companion = quest_source.with_name(
            quest_source.name.replace(
                "_QuestData.user.3.json", "_BossZakoLayout.user.3.json"
            )
        )
        layout_sources = [companion] if companion.exists() else []
    result = []
    for source in dict.fromkeys(layout_sources):
        layout = _typed(_read_json(source), LAYOUT_TYPE, source)
        result.extend(
            _typed(item, MAIN_TARGET_TYPE, source)
            for item in layout["_MainTargetDataList"]
        )
    return result


def _main_target_key(main: dict) -> tuple[str, int, str, str]:
    return (
        _symbol(main["_EmID"]),
        int(main["_StoryTargetID"]),
        _symbol(main["_RoleID"]),
        _symbol(main["_LegendaryID"]),
    )


def _array(data: dict, field: str, item_type: str) -> list[dict]:
    wrapper = data[field]
    expected = f"ace.cInstanceGuidArray`1<{item_type}>"
    return wrapper[expected]["_DataArray"]


def _guid_index(
    data: dict, field: str, item_type: str, source: Path
) -> dict[str, dict]:
    result = {}
    for suffix in ("", "_MR"):
        row_type = item_type + suffix
        for wrapped in _array(
            data=data,
            field=field + suffix,
            item_type=row_type,
        ):
            item = _typed(
                data=wrapped,
                item_type=row_type,
                source=source,
            )
            guid = item["_InstanceGuid"]
            if guid in result:
                raise ValueError(f"Duplicate {item_type} GUID {guid} in {source}")
            result[guid] = item
    return result


def _multi_entries(table: dict, source: Path) -> list[dict]:
    entries = [
        _typed(
            data=item,
            item_type=COUNT_TYPE if COUNT_TYPE in item else COUNT_TYPE + "_MR",
            source=source,
        )
        for item in table["_MultiRateTbl"]
    ]
    counts = [entry["_Count"] for entry in entries]
    if len(counts) != len(set(counts)):
        raise ValueError(
            f"Duplicate _Count in multiplayer table {table['_InstanceGuid']}: {source}"
        )
    return entries


def _guid(data: dict, field: str, wrapper_type: str) -> str:
    return data[field][wrapper_type]["Value"]


def _symbol(value: Any) -> str:
    return ENUM_PREFIX.sub("", str(value))


def _read_json(source: Path) -> Any:
    with source.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _typed(data: Any, item_type: str, source: Path) -> dict:
    if isinstance(data, list):
        if len(data) != 1:
            raise ValueError(f"Expected one {item_type} record: {source}")
        data = data[0]
    value = data.get(item_type) if isinstance(data, dict) else None
    if not isinstance(value, dict):
        raise ValueError(f"Missing {item_type}: {source}")
    return value
