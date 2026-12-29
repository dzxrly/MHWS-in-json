"""Game quest list, with one entry per assignment and one row per target instance."""

from collections import defaultdict
import json
from pathlib import Path
import re

from src.database.missions.build import (
    _enemy_name,
    _enum_symbol,
    _quest_text,
    _typed_conditions,
    MissionCatalog,
    load_mission_catalog,
)
from src.database.missions.health import quest_rank
from src.database.missions.text import MissionTextResolver
from src.shared.source.repository import SourceRepository
from src.shared.text.catalog import TextSource

from .locales import SITE_LANGUAGES
from .mission_catalog import QUEST_CATEGORIES, load_monster_icons, quest_category
from .mission_hitzones import HITZONE_NAME, TEXT_NAME, MissionHitzones
from .mission_labels import MISSION_LABELS
from .mission_rates import load_combat_profile, load_speed_bounds, target_combat
from .mission_speed_variation import load_motion_sizes, motion_phases, target_sizes

INDEX_NAME = "missions/index.json"
QUESTS_DIR = "missions/quests"
REWARDS_DIR = "STM/GameDesign/Mission/_UserData/_Reward"
ITEM_TABLE = "STM/GameDesign/Common/Item/itemData.user.3.json"
STAGE_TEXT = {
    "ST101": "RefEnvironment_0000_0000",
    "ST102": "RefEnvironment_0000_0001",
    "ST103": "RefEnvironment_0000_0002",
    "ST104": "RefEnvironment_0000_0003",
    "ST105": "RefEnvironment_0000_0004",
    "ST106": "RefEnvironment_MR_0000_0006",
    "ST401": "RefEnvironment_0000_0005",
    "ST402": "RefEnvironment_0001_0004",
    "ST403": "RefEnvironment_0001_0003",
    "ST405": "RefEnvironment_0001_0005",
}
QUEST_TYPE_TEXT = {
    "HUNTING": "RefQuest_0001_000",
    "KILL": "RefQuest_0001_001",
    "CAPTURE": "RefQuest_0001_002",
    "TRANSPORT": "RefQuest_0001_003",
    "SPECIAL": "RefQuest_0001_005",
}
RANK_TEXT = {
    "low": "RefQuest_0018_002_000",
    "high": "RefQuest_0018_002_001",
    "master": "RefGeneral_MR_0019_001_m",
}
FORM_TEXT = {
    "NORMAL": "EnemyText_LEGENDARY_NAME",
    "KING": "EnemyText_LEGENDARY_KING_NAME",
}
OBJECTIVES = {
    "EM_BOSS_HUNTING": "HUNTING",
    "EM_BOSS_KILL": "KILL",
    "EM_BOSS_CAPTURE": "CAPTURE",
    "EM_ZAKO_KILL": "KILL",
    "ITEM": "TRANSPORT",
}
MESSAGE_TAG = re.compile(pattern=r"</?(?:STYLE|COLOR)(?: [^>]+)?>|<REF [^>]+>")
JAPANESE_EPITHET = re.compile(pattern=r"<EMIDJP ([^>]+)>")
LISTENER_VARIANT = re.compile(pattern=r'<LSNR "([^"]*)" "([^"]*)"(?: "([^"]*)")?>')


def _reward_pools(repository: SourceRepository, mission_ids: set[str]) -> dict:
    tables = {}
    for name in ("CommonRewardData", "AddRewardData"):
        groups = defaultdict(list)
        for row in repository.table(relative_path=f"{REWARDS_DIR}/{name}.user.3.json"):
            if row["itemId"] != "NONE" and row["num"] > 0:
                groups[row["tableId"]].append(
                    {
                        "item": row["itemId"],
                        "quantity": row["num"],
                        "probability": row["probability"],
                    }
                )
        tables[name] = dict(groups)

    result = {}
    for row in repository.table(
        relative_path=f"{REWARDS_DIR}/QuestRewardSetting.user.3.json"
    ):
        if row["missionID"] not in mission_ids:
            continue
        rewards = []
        for field, table, group in (
            ("commonRewardTableId", "CommonRewardData", "commonReward"),
            ("targetAddRewardTableId", "AddRewardData", "targetReward"),
            ("questAddRewardTableId", "AddRewardData", "questReward"),
        ):
            if row[field]:
                rewards.extend(
                    {**item, "group": group} for item in tables[table][row[field]]
                )
        result[row["missionID"]] = rewards
    return result


def _story_rewards(repository: SourceRepository) -> dict:
    rewards = defaultdict(list)
    for row in repository.table(
        relative_path=f"{REWARDS_DIR}/MissionRewardData.user.3.json"
    ):
        items = [
            {"item": item, "quantity": count}
            for item, count in zip(row["ItemId"], row["ItemNum"], strict=True)
            if count > 0
        ]
        rewards[row["MissonId"]].append(
            {
                "rank": row["MissionRank"].removeprefix("RANK_"),
                "items": items,
                "money": row["Money"],
                "points": row["SurveyPoint"],
                "hrPoints": row["HunterRankPoint"],
            }
        )
    return rewards


def _common_reward_slots(repository: SourceRepository) -> list[dict]:
    path = repository.root / REWARDS_DIR / "QuestRewardVariousData.user.3.json"
    settings = json.loads(s=path.read_text(encoding="utf-8"))[0][
        "app.user_data.QuestRewardVariousData"
    ]
    return [
        {
            "count": settings["_QuestCommonRewardConfirmNum"] + row["addLotNum"],
            "probability": row["probability"],
        }
        for row in repository.table(
            relative_path=f"{REWARDS_DIR}/RewardLotProbabilityTable.user.3.json"
        )
        if row["tableId"] == settings["_QuestCommonRewardLotProbabilityTableId"]
    ]


def _spawn_text(entry: dict, names: list[str], labels: dict[str, str]) -> str:
    condition = entry["_PopType"].split()[-1]
    value, extra = entry["_ConditionValue_1"], entry["_ConditionValue_2"]
    if condition == "REMAIN_HP":
        return labels[condition].format(
            index=value + 1,
            name=names[value],
            extra=extra,
        )
    return labels[condition].format(
        count=value,
        extra=extra,
    )


def _prepare_site_data(
    repository: SourceRepository,
) -> tuple[MissionCatalog, dict, list, MissionHitzones]:
    """Resolve resource relationships and combat values before choosing a locale."""
    natives = repository.root
    enums_path = natives.parent / "Enums_Internal.json"
    catalog = load_mission_catalog(
        natives_dir=natives,
        enums_path=enums_path,
        repository=repository,
    )
    item_guids = {
        row["ItemId"]: row["RawName"]
        for row in repository.table(relative_path=ITEM_TABLE)
    }
    fixed_items = {
        fixed_id: item_id
        for item_id, fixed_id in json.loads(s=enums_path.read_text(encoding="utf-8"))[
            "app.ItemDef.ID_Fixed"
        ].items()
    }
    reward_pools = _reward_pools(
        repository=repository,
        mission_ids={_enum_symbol(value=q.data["_MissionId"]) for q in catalog.quests},
    )
    reward_slots = _common_reward_slots(repository=repository)
    story_rewards = _story_rewards(repository=repository)
    icons = load_monster_icons(repository=repository)
    speed_bounds = load_speed_bounds(natives=natives)
    size_tables = load_motion_sizes(natives=natives)
    hitzones = MissionHitzones(repository=repository)
    profiles = {}
    phases = {}
    quests = []
    for record in catalog.quests:
        q = record.data
        mission_id = _enum_symbol(value=q["_MissionId"])
        stage = _enum_symbol(value=q["_Stage"])
        rank = quest_rank(level=q["_QuestLv"])
        order = q["_OrderCondition"]["app.user_data.QuestData.cOrderCondition"]
        targets = []
        for i, clear in enumerate(
            _typed_conditions(
                data=q["_ClearCondition"],
                source=record.source,
            )
        ):
            kind = _enum_symbol(value=clear["_TargetType"])
            for j, wrapped in enumerate(clear["_TargetInfoArray"]):
                target = wrapped["app.user_data.QuestData.cClearCondition.cTargetInfo"]
                fixed_id = target["_TargetIDValue"]
                enemy = None
                item = None
                if kind == "ITEM":
                    item = fixed_items[fixed_id]
                else:
                    enemy = catalog.fixed_enemy_ids[fixed_id]
                value = target["_TargetValue"]
                is_hp = kind == "EM_BOSS_REMAIN_HP"
                state = _enum_symbol(value=target["_LegendaryID"])
                data = {
                    "id": enemy,
                    "item": item,
                    "icon": icons.get(enemy),
                    "state": state,
                    "count": 1 if is_hp else value,
                    "objective": kind,
                    "value": value,
                    "spawn": None,
                    "combat": None,
                }
                row = catalog.difficulty.targets.get((mission_id, i, j))
                role = _enum_symbol(value=target["_RoleID"])
                if row is not None:
                    profile_key = (enemy, role, rank)
                    if profile_key not in profiles:
                        profiles[profile_key] = load_combat_profile(
                            natives=natives,
                            enemy=enemy,
                            role=role,
                            rank=rank,
                        )
                    combat = target_combat(
                        row=row,
                        profile=profiles[profile_key],
                        enemy=enemy,
                        state=state,
                        rank=rank,
                        max_players=order["_MaxPlayerNum"],
                        speed_bounds=speed_bounds,
                    )
                    phase_key = (enemy, rank)
                    if phase_key not in phases:
                        phases[phase_key] = motion_phases(
                            natives=natives,
                            enemy=enemy,
                            upper=rank == 2,
                        )
                    combat["phases"] = phases[phase_key]
                    combat["sizes"] = target_sizes(row=row, size_tables=size_tables)
                    data["combat"] = combat
                hitzones.bind(
                    target=data,
                    role=role,
                    stage=stage,
                )
                targets.append(data)
        waves = q["_BossRushParams"]
        if waves:
            for target, wave in zip(targets, waves, strict=True):
                target["spawn"] = wave["app.user_data.QuestData.cBossRushParam"]
        quest_type = _enum_symbol(value=q["_QuestType"])
        sub_bosses = hitzones.sub_bosses(
            quest=q,
            stage=stage,
            icons=icons,
        )
        quests.append(
            {
                "id": mission_id,
                "record": record,
                "categoryKey": quest_category(record=record),
                "type": quest_type,
                "rankKey": {1: "low", 2: "high", 3: "master"}[rank],
                "stars": q["_QuestLv"],
                "hr": order["_OrderHR"],
                "mr": order["_OrderMR"],
                "maxPlayers": order["_MaxPlayerNum"],
                "timeLimit": q["_TimeLimit"],
                "faints": q["_QuestLife"],
                "money": q["_RemMoney"],
                "points": q["_AddPoint"],
                "hrPoints": q["_HRPoint"],
                "stage": STAGE_TEXT[stage],
                "prerequisite": _enum_symbol(value=order["_PremiseMission"]),
                "targets": targets,
                **({"subBosses": sub_bosses} if sub_bosses else {}),
                "rewards": reward_pools[mission_id],
                "rewardSlots": reward_slots,
                "rankRewards": story_rewards.get(mission_id, []),
            }
        )
    setting_path = natives / "STM/GameDesign/Mission/_UserData/QuestSetting.user.3.json"
    settings = json.loads(s=setting_path.read_bytes())[0]["app.user_data.QuestSetting"]
    counter_order = {}
    for field in ("_MainStorySortData", "_FreeQuestSortData"):
        reference = settings[field]
        if reference is None:
            continue
        path = reference["app.user_data.QuestSortData"]["path"]
        for row in repository.table(relative_path=f"STM/{path}.3.json"):
            counter_order[row["MissionId"]] = row["Index"]
    # Categories without a counter sort table retain the catalog's mission ID order.
    category_order = {key: index for index, key in enumerate(iterable=QUEST_CATEGORIES)}
    quests.sort(
        key=lambda quest: (
            category_order[quest["categoryKey"]],
            counter_order.get(quest["id"], float("inf")),
        )
    )
    return catalog, item_guids, quests, hitzones


def _localize_combat(combat: dict | None, labels: dict[str, str]) -> dict | None:
    if combat is None:
        return None
    actions = []
    for raw in combat["actions"]:
        action = raw.copy()
        branch = action.pop("variant")
        key = action["name"]
        name = labels.get(
            key,
            key.removeprefix("arkveld."),
        )
        if branch is not None:
            name += (
                labels["actionDefault"]
                if branch == 0
                else labels["actionVariant"].format(index=branch)
            )
        actions.append({**action, "name": name})
    shells = []
    for raw in combat["shells"]:
        name = raw["name"]
        shell = {
            **raw,
            "name": labels.get(
                name,
                name,
            ),
        }
        if "sources" in shell:
            shell["sources"] = [
                {**source, "name": labels[source["name"]]} for source in raw["sources"]
            ]
        shells.append(shell)
    return {
        **combat,
        "actions": actions,
        "shells": shells,
        "phases": {labels[key]: rate for key, rate in combat["phases"].items()},
        "damageConditions": [
            {**row, "name": labels[row["name"]]} for row in combat["damageConditions"]
        ],
        "incomingConditions": [
            {**row, "name": labels[row["name"]]} for row in combat["incomingConditions"]
        ],
    }


def _display_text(value: str, text: MissionTextResolver) -> str:
    value = JAPANESE_EPITHET.sub(
        repl=lambda match: text.get_name(name=f"EnemyText_JP_NAME_{match[1]}"),
        string=value,
    )
    # The website has no player character. Use the game's neutral listener
    # wording when present, otherwise the first variant.
    value = LISTENER_VARIANT.sub(
        repl=lambda match: match[3] if match[3] is not None else match[1],
        string=value,
    )
    return MESSAGE_TAG.sub(
        repl="",
        string=value,
    )


def _localize_identity(raw: dict, text: MissionTextResolver) -> dict:
    target = raw.copy()
    form = FORM_TEXT.get(target["state"])
    if target["id"] is not None and form:
        form_name = text.local_name(name=f"{form}_{target['id']}")
        if form_name:
            target["formName"] = form_name
    if "roleGuid" in target:
        target["roleName"] = text.get_guid(guid=target.pop("roleGuid"))
    return target


def _localize_site_data(
    catalog: MissionCatalog,
    item_guids: dict,
    quests: list,
    text_source: TextSource,
    locale: str,
) -> dict:
    text = MissionTextResolver(
        source=text_source,
        language_id=SITE_LANGUAGES[locale],
    )
    labels = MISSION_LABELS[locale]
    categories = {
        key: text.get_name(name=name) for key, name in QUEST_CATEGORIES.items()
    }
    ranks = {key: text.get_name(name=name) for key, name in RANK_TEXT.items()}
    types = {
        "BOSSRUSH": labels["BOSSRUSH"],
        "ARENA": labels["ARENA"],
        **{key: text.get_name(name=name) for key, name in QUEST_TYPE_TEXT.items()},
    }
    item_names = {
        item: text.get_guid(guid=guid) or item for item, guid in item_guids.items()
    }
    localized = []
    for base in quests:
        quest = base.copy()
        record = quest.pop("record")
        msg = record.data["_QuestMsg"]["app.user_data.QuestData.cQuestMsg"]
        for key, field, suffix in (
            ("name", "_TitleMsg", "100"),
            ("client", "_ClientNameMsg", "101"),
            ("description", "_DetailMsg", "102"),
        ):
            quest[key] = _display_text(
                value=_quest_text(
                    record=record,
                    text=text,
                    guid=msg[field],
                    suffix=suffix,
                    mission_id=quest["id"],
                ),
                text=text,
            )
        names = [
            (
                item_names[target["item"]]
                if target["item"] is not None
                else _enemy_name(
                    catalog=catalog,
                    text=text,
                    enemy_id=target["id"],
                )
            )
            for target in base["targets"]
        ]
        targets = []
        for raw, name in zip(
            base["targets"],
            names,
            strict=True,
        ):
            target = _localize_identity(
                raw=raw,
                text=text,
            )
            kind = target["objective"]
            value = target.pop("value")
            target.pop("item")
            wave = target["spawn"]
            targets.append(
                {
                    **target,
                    "name": name,
                    "objective": (
                        labels["remainHp"].format(hp=value)
                        if kind == "EM_BOSS_REMAIN_HP"
                        else types[OBJECTIVES[kind]]
                    ),
                    "spawn": (
                        _spawn_text(
                            entry=wave,
                            names=names,
                            labels=labels,
                        )
                        if wave
                        else ""
                    ),
                    "combat": _localize_combat(
                        combat=target["combat"],
                        labels=labels,
                    ),
                }
            )
        if "subBosses" in base:
            quest["subBosses"] = [
                {
                    **_localize_identity(
                        raw=sub,
                        text=text,
                    ),
                    "name": _enemy_name(
                        catalog=catalog,
                        text=text,
                        enemy_id=sub["id"],
                    ),
                }
                for sub in base["subBosses"]
            ]
        localized.append(
            {
                **quest,
                "category": categories[quest["categoryKey"]],
                "type": types[quest["type"]],
                "rank": ranks[quest["rankKey"]],
                "stage": text.get_name(name=quest["stage"]),
                "targets": targets,
                "rewards": [
                    {
                        "name": item_names[row["item"]],
                        "quantity": row["quantity"],
                        "probability": row["probability"],
                        "group": labels[row["group"]],
                    }
                    for row in base["rewards"]
                ],
                "rankRewards": [
                    {
                        **row,
                        "items": [
                            {
                                "name": item_names[item["item"]],
                                "quantity": item["quantity"],
                            }
                            for item in row["items"]
                        ],
                    }
                    for row in base["rankRewards"]
                ],
            }
        )
    by_id = {quest["id"]: quest["name"] for quest in localized}
    for quest in localized:
        key = quest["prerequisite"]
        quest["prerequisite"] = ""
        if key.startswith("MISSION_"):
            quest["prerequisite"] = by_id.get(key) or _display_text(
                value=next(
                    (
                        label
                        for suffix in ("100", "000")
                        if (label := text.get_name(name=f"Mission{key[8:]}_{suffix}"))
                    ),
                    key,
                ),
                text=text,
            )
    listed_categories = {quest["categoryKey"] for quest in localized}
    return {
        "categories": [
            {"key": key, "label": name}
            for key, name in categories.items()
            if key in listed_categories
        ],
        "quests": localized,
    }


def build_site_data(repository: SourceRepository, text_source: TextSource) -> dict:
    catalog, item_guids, quests, _ = _prepare_site_data(repository=repository)
    return _localize_site_data(
        catalog=catalog,
        item_guids=item_guids,
        quests=quests,
        text_source=text_source,
        locale="zh-hans",
    )


def quest_file_name(quest_id: str) -> str:
    return f"{QUESTS_DIR}/{quest_id}.json"


def _solo_hp(target: dict) -> list[int]:
    combat = target.get("combat")
    if not combat:
        return []
    solo = next(
        (party for party in combat["parties"] if party["players"] == 1),
        None,
    )
    if solo is None:
        return []
    return sorted({entry["hp"] for entry in solo["health"]})


def build_mission_index(data: dict) -> dict:
    return {
        "categories": data["categories"],
        "quests": [
            {
                "id": quest["id"],
                "name": quest["name"],
                "category": quest["category"],
                "categoryKey": quest["categoryKey"],
                "type": quest["type"],
                "rank": quest["rank"],
                "rankKey": quest["rankKey"],
                "stars": quest["stars"],
                "hr": quest["hr"],
                "mr": quest["mr"],
                "stage": quest["stage"],
                "targets": [
                    {
                        "id": target["id"],
                        "name": target["name"],
                        "icon": target["icon"],
                        "state": target["state"],
                        "count": target["count"],
                        **(
                            {"formName": target["formName"]}
                            if "formName" in target
                            else {}
                        ),
                        **(
                            {"soloHp": solo_hp}
                            if (solo_hp := _solo_hp(target=target))
                            else {}
                        ),
                    }
                    for target in quest["targets"]
                ],
            }
            for quest in data["quests"]
        ],
    }


def _write_json(path: Path, data: dict) -> None:
    path.write_text(
        data=json.dumps(
            obj=data,
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )


def _write_missions(output_dir: Path, data: dict) -> None:
    quests_dir = output_dir / QUESTS_DIR
    quests_dir.mkdir(
        parents=True,
        exist_ok=True,
    )
    _write_json(
        path=output_dir / INDEX_NAME,
        data=build_mission_index(data=data),
    )
    for quest in data["quests"]:
        quest_path = output_dir / quest_file_name(quest_id=quest["id"])
        _write_json(
            path=quest_path,
            data=quest,
        )


def export_mission_locales(
    *,
    output_dir: Path,
    repository: SourceRepository,
    text_source: TextSource,
) -> None:
    catalog, item_guids, quests, hitzones = _prepare_site_data(repository=repository)
    shared = output_dir / HITZONE_NAME
    shared.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    _write_json(
        path=shared,
        data={"profiles": hitzones.profiles},
    )
    for locale in SITE_LANGUAGES:
        data = _localize_site_data(
            catalog=catalog,
            item_guids=item_guids,
            quests=quests,
            text_source=text_source,
            locale=locale,
        )
        _write_missions(
            output_dir=output_dir / locale,
            data=data,
        )
        _write_json(
            path=output_dir / locale / TEXT_NAME,
            data=hitzones.localize(
                text=MissionTextResolver(
                    source=text_source,
                    language_id=SITE_LANGUAGES[locale],
                ),
                locale=locale,
            ),
        )
