"""Shared, quest-selected hitzones. Resolve all gameplay GUIDs before localization."""

from collections import Counter
from functools import cached_property
from pathlib import Path

from src.database.missions.build import _enum_symbol
from src.database.missions.difficulty import ZERO_GUID, _array
from src.database.missions.health import _record
from src.database.missions.text import MissionTextResolver
from src.shared.source.repository import SourceRepository

from . import mission_hitzone_rules as rules
from .mission_hitzone_labels import HITZONE_LABELS
from .mission_rates import _referenced

HITZONE_NAME = "missions/hitzones.json"
TEXT_NAME = "missions/hitzone_text.json"
COLUMNS = (
    "_Slash",
    "_Blow",
    "_Shot",
    "_Fire",
    "_Water",
    "_Thunder",
    "_Ice",
    "_Dragon",
    "_Stun",
)


def _indexed(data: dict, name: str) -> dict:
    item_type = f"app.user_data.EmParamParts.c{name}"
    entries = _array(
        data=data,
        field=f"_{name}Array",
        item_type=item_type,
    )
    result = {}
    for entry in entries:
        row = entry[item_type]
        key = row["_InstanceGuid"]
        if key in result:
            raise ValueError(f"Duplicate {item_type} GUID {key}")
        result[key] = row
    return result


class EnemyHitzones:
    def __init__(self, stm: Path, enemy: str):
        self.stm = stm
        self.enemy = enemy
        resident = _record(
            path=stm
            / f"GameDesign/Enemy/Resident/{enemy.title()}_Resident.user.3.json",
            type_name="app.user_data.EnemyResident",
        )
        data = _referenced(
            stm=stm,
            field=resident["_Parts"],
            type_name="app.user_data.EmParamParts",
        )
        self.parts = _indexed(
            data=data,
            name="Parts",
        )
        self.meats = {
            guid: [row[field] for field in COLUMNS]
            for guid, row in _indexed(
                data=data,
                name="Meat",
            ).items()
        }
        self.scars = list(
            _indexed(
                data=data,
                name="ScarPoint",
            ).values()
        )
        self.weak = list(
            _indexed(
                data=data,
                name="WeakPoint",
            ).values()
        )
        self.keys = {}
        counts = Counter()
        for guid, part in self.parts.items():
            symbol = _enum_symbol(value=part["_PartsType"])
            counts[symbol] += 1
            self.keys[guid] = (
                f"{symbol}:{counts[symbol]}"
                if symbol == "HIDE" or counts[symbol] > 1
                else symbol
            )
        self.groups = set()
        for entry in data["_LegendaryScarNumArray"]:
            row = entry["app.user_data.EmParamParts.LegendaryScarNumData"]
            if row["Num"] > 0:
                self.groups.add(_enum_symbol(value=row["Group"]))

    @cached_property
    def stage_resident(self) -> dict:
        return _record(
            path=self.stm
            / f"GameDesign/Enemy/CommonData/StageResident/Data/{self.enemy.title()}_StageResident.user.3.json",
            type_name="app.user_data.EnemyStageResident",
        )

    @cached_property
    def unique(self) -> dict:
        data = _referenced(
            stm=self.stm,
            field=self.stage_resident["_Unique"],
            type_name="app.user_data.EmParamUnique",
        )
        species, variant, _ = self.enemy.split("_")
        return data["_SpeciesInfo"][f"app.c{species.title()}_{variant}ParamUniqueInfo"]

    @cached_property
    def legendary_scars(self) -> list[tuple[str, str]]:
        if not self.groups:
            return []
        if self.enemy == "EM0100_51_0":
            by_type = {
                self.keys[p["_LinkPartsGuid"]]: (p["_LinkPartsGuid"], p["_MeatGuid"])
                for p in self.scars
            }
            return [by_type[part] for part in rules.GUARDIAN_FULGUR_SCARS]
        data = _referenced(
            stm=self.stm,
            field=self.stage_resident["_Constraint"],
            type_name="app.user_data.ConstraintData",
        )
        pairs = {}
        for wrapped in data["_CategoryDataArray"]:
            category = wrapped["app.user_data.ConstraintData.cCategoryData"]
            if _enum_symbol(value=category["_FixedID"]) != "LegendaryScar":
                continue
            for entry in category["_ConstraintInfoArray"]:
                info = entry["app.user_data.ConstraintData.cConstraintInfo"]
                scar = info["_ExtendData"][
                    "app.EnemyConstraintExtendData_LegendaryScar"
                ]
                if _enum_symbol(value=scar["_Group"]) not in self.groups:
                    continue
                for index in (1, 2):
                    part = scar[f"_LinkPartsGuid_{index}"]["app.cEmParamGuid_Parts"][
                        "Value"
                    ]
                    meat = scar[f"_LinkMeatGuid_{index}"]["app.cEmParamGuid_Meats"][
                        "Value"
                    ]
                    if meat != ZERO_GUID:
                        pairs[part, meat] = None
        return list(pairs)

    def profile(
        self, *, note: str | None, tempered: bool, hard: bool | None, stage: str
    ) -> dict:
        rows = []

        def add(
            *, part: str, state: str, kind: str, meat: str, default: str | None = None
        ):
            values = self.meats[meat]
            row = {"part": part, "state": state, "kind": kind, "values": values}
            if default is not None and self.meats[default] != values:
                row["baseline"] = self.meats[default]
            rows.append(row)

        slots = {}
        if self.enemy == "EM0027_00_0":
            slots = rules.barrier_slots(unique=self.unique)
        elif self.enemy == "EM0152_00_0":
            slots = rules.arm_slots(
                unique=self.unique,
                stage=stage,
            )
        for index, (guid, part) in enumerate(iterable=self.parts.items()):
            for kind, state, meat, default in rules.part_states(
                enemy=self.enemy,
                part=part,
                index=index,
                note=note,
                slots=slots,
            ):
                add(
                    part=self.keys[guid],
                    state=state,
                    kind=kind,
                    meat=meat,
                    default=default,
                )

        conversions = {}
        if note == "king":
            conversions = rules.scar_conversions(
                enemy=self.enemy,
                unique=self.unique,
                hard=hard,
            )
        heat = {}
        if self.enemy == "EM0078_00_0":
            heat, geyser = rules.heat_meats(unique=self.unique)
        wounds = [(p["_LinkPartsGuid"], p["_MeatGuid"], "scar") for p in self.scars]
        if tempered:
            wounds.extend(
                (part, meat, "temperedScar") for part, meat in self.legendary_scars
            )
        for guid, meat, state in wounds:
            key = self.keys[guid]
            if guid in heat:
                for phase, replacement in heat[guid].items():
                    add(
                        part=key,
                        state=phase + "Scar",
                        kind="scar",
                        meat=replacement,
                    )
            else:
                add(
                    part=key,
                    state=state,
                    kind="scar",
                    meat=conversions.get(meat, meat),
                    default=meat,
                )
            if heat:
                add(
                    part=key,
                    state="geyserScar",
                    kind="scar",
                    meat=geyser,
                )

        counts = Counter(p["_LinkPartsGuid"] for p in self.weak)
        seen = Counter()
        for point in self.weak:
            guid = point["_LinkPartsGuid"]
            seen[guid] += 1
            state = f"weak:{seen[guid]}" if counts[guid] > 1 else "weak"
            add(
                part="unlinked" if guid == ZERO_GUID else self.keys[guid],
                state=state,
                kind="weak",
                meat=point["_MeatGuid"],
            )
        profile = {"rows": rows}
        if any("baseline" in row for row in rows):
            profile["note"] = note
        if any(row["state"] == "missed" for row in rows):
            profile["note"] = "omegaBoost"
        return profile


class MissionHitzones:
    def __init__(self, repository: SourceRepository):
        self.stm = repository.root / "STM"
        common = _record(
            path=self.stm
            / "GameDesign/Enemy/CommonData/Data/EnemyIndividualCommonData.user.3.json",
            type_name="app.user_data.EnemyIndividualCommonData",
        )
        self.bosses = set()
        for entry in next(iter(common["_Data"].values()))["_ParamList"]:
            param = entry["app.user_data.EnemyIndividualCommonData.cCommonParam"]
            if _enum_symbol(value=param["_Category"]) == "BOSS":
                self.bosses.add(_enum_symbol(value=param["EnumValue"]))
        self.part_names = {
            row["EmPartsType"]: row["EmPartsName"]
            for row in repository.table(
                relative_path="STM/GameDesign/Common/Enemy/EnemyPartsTypeData.user.3.json"
            )
        }
        self.enemies = {
            row["enemyId"]: row
            for row in repository.table(
                relative_path="STM/GameDesign/Common/Enemy/EnemyData.user.3.json"
            )
        }
        self.sources = {}
        self.profiles = {}
        self.identities = {}

    def bind(self, *, target: dict, role: str, stage: str) -> None:
        enemy = target["id"]
        if enemy not in self.bosses:
            return
        if role != "NORMAL":
            field = {
                "BOSS": "EnemyExtraName",
                "ROLE_COLLAB_01": "EnemyExtraName",
                "FRENZY": "EnemyFrenzyName",
            }[role]
            target["roleGuid"] = self.enemies[enemy][field]
        note = rules.adjustment(
            enemy=enemy,
            role=role,
            state=target["state"],
        )
        if enemy not in self.sources:
            self.sources[enemy] = EnemyHitzones(
                stm=self.stm,
                enemy=enemy,
            )
        source = self.sources[enemy]
        tempered = target["state"] in {"NORMAL", "KING"} and bool(
            source.legendary_scars
        )
        # Only Chatacabra reads stage-specific coatings. Uth Duna has two
        # King conversion lists selected by the same Hard flag as combat.
        terrain = stage if enemy == "EM0152_00_0" else None
        hard = None
        if enemy == "EM0157_00_0" and note == "king" and target.get("combat"):
            hard = target["combat"]["factors"]["hard"]
        key = (enemy, note, tempered, hard, terrain)
        if key not in self.identities:
            profile = source.profile(
                note=note,
                tempered=tempered,
                hard=hard,
                stage=stage,
            )
            suffix = note or ("tempered" if tempered else "default")
            name = f"{enemy}:{suffix}"
            if terrain:
                name += f":{terrain}"
            if name in self.profiles and profile != self.profiles[name]:
                raise ValueError(f"Conflicting hitzone profiles for {key}")
            self.profiles[name] = profile
            self.identities[key] = name
        target["hitzoneId"] = self.identities[key]

    def sub_bosses(self, *, quest: dict, stage: str, icons: dict) -> list[dict]:
        grouped = {}
        for wrapped in quest["_SubBossInfoArray"]:
            info = wrapped["app.user_data.QuestData.cSubBossInfo"]
            enemy = _enum_symbol(value=info["_EmID"])
            if enemy not in self.bosses:
                continue
            role = _enum_symbol(value=info["_RoleID"])
            state = _enum_symbol(value=info["_LegendaryID"])
            target = {"id": enemy, "icon": icons.get(enemy), "state": state, "count": 1}
            self.bind(
                target=target,
                role=role,
                stage=stage,
            )
            key = (enemy, role, state, target["hitzoneId"])
            if key in grouped:
                grouped[key]["count"] += 1
            else:
                grouped[key] = target
        return list(grouped.values())

    def localize(self, *, text: MissionTextResolver, locale: str) -> dict:
        labels = HITZONE_LABELS[locale]
        parts, states, notes = {}, {}, {}
        for profile in self.profiles.values():
            if "note" in profile:
                notes[profile["note"]] = labels[profile["note"]]
            for row in profile["rows"]:
                key = row["part"]
                if key not in parts:
                    symbol, _, number = key.partition(":")
                    if symbol in {"HIDE", "unlinked"}:
                        name = labels[symbol]
                    else:
                        name = text.get_guid(guid=self.part_names[symbol])
                        if symbol.endswith("_HIDE"):
                            name = labels["hiddenNamed"].format(name=name)
                    parts[key] = f"{name} {number}" if number else name
                key = row["state"]
                symbol, _, number = key.partition(":")
                states[key] = labels[symbol] + (f" {number}" if number else "")
        return {"parts": parts, "states": states, "notes": notes}
