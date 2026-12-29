"""Export independent, unscaled RCOL hits and the modifiers for each shot."""

from collections import defaultdict
import json
from pathlib import Path

from config import ENUMS_PATH, SUPPORT_FILES
from src.processed_data.bowguns.exporter import (
    HEAVY_BOWGUN_PATH,
    LIGHT_BOWGUN_PATH,
    SHELL_LEVELS,
)
from src.shared.action_values.action_map import parse_mapping_conditions
from src.shared.action_values.catalog import (
    ACTION_DATA_RELATIVE,
    mapping_representatives,
)
from src.shared.source.user3 import normalize
from src.shared.text.bowgun import compressed_ammo_symbol

from .bowgun_text import export_bowgun_text
from .hit_status import fixed_status, status_types

OUTPUT_NAME = "bowgun_ammo/data.json"

# Group representatives are ActionMap symbols. Weapon and skill arrays instead
# use WeaponGunDef.SHELL_TYPE, even when the displayed enum in a row is NORMAL.
GROUPS = {
    "physical": ("PENETRATE_LV1", "NORMAL_LV1", "SHOT_GUN"),
    "element": ("FIRE", "WATER", "ELEC", "ICE", "DRAGON"),
    "special": ("GRENADE", "MORTAR_PARENT", "SLASH", "RYUUGEKI"),
    "status": ("POISON", "PARALYSE", "SLEEP", "STAMINA"),
    "support": ("HEAL", "KIJIN", "KOUKA", "CAPTURE"),
}
SHELL_TYPES = {
    "NORMAL_LV1": "NORMAL",
    "PENETRATE_LV1": "PENETRATE",
    "MORTAR_PARENT": "MORTAR",
}
CUSTOM_FIELDS = {
    "NORMAL": "_NormalBullet_CustomAttackRate",
    "PENETRATE": "_PenetrateBullet_CustomAttackRate",
    "SHOT_GUN": "_ShotgunBullet_CustomAttackRate",
}
BALLISTIC_TYPES = ("NORMAL", "PENETRATE", "SHOT_GUN", *GROUPS["element"])
STAGES = {
    "NORMAL_LV1": "impact",
    "PENETRATE_LV1": "pierce",
    "PENETRATE_LV2": "pierce",
    "PENETRATE_LV3": "pierce",
    "SHOT_GUN": "pellet",
    **dict.fromkeys(
        GROUPS["element"],
        "pierce",
    ),
    "DRAGON_CHARGE": "charge",
    "DRAGON_CHARGE_BLAST": "chargeBlast",
    "GRENADE": "impact",
    "GRENADE_BLAST": "blast",
    "MORTAR_PARENT": "impact",
    "MORTAR_CHILD": "child",
    "MORTAR_BLAST": "blast",
    "SLASH": "impact",
    "SLASH_BLAST": "slash",
    "RYUUGEKI": "blast",
    "RYUUGEKI_CHILD": "child",
    **dict.fromkeys(
        GROUPS["status"],
        "status",
    ),
    "HEAL": "heal",
    "KIJIN": "status",
    "KOUKA": "status",
    "CAPTURE": "status",
}


def _payload(wrapper):
    (data,) = wrapper.values()
    return data


def _param(*, root, name):
    path = root / ACTION_DATA_RELATIVE / f"{name}.user.3.json"
    return _payload(wrapper=json.loads(s=path.read_text(encoding="utf-8"))[0])


def _ballistics(*, root, types, fixed):
    skill = _param(
        root=root,
        name="Common/GlobalParam/Part/PlayerSkillParam",
    )
    extra = _param(
        root=root,
        name="Common/GlobalParam/Part/PlayerSkillParam02",
    )
    result = {}
    for wp, compressed in (("Wp12", False), ("Wp13", False), ("Wp12", True)):
        key = f"_Ballistic_{wp}"
        source = extra if compressed else skill
        packs = source[f"{key}Data"]
        if compressed:
            # Param02 stores fixed shell IDs, not the ordinary array offsets.
            packs = {
                int(row["_ShellType"].split("]")[0][1:]): row
                for row in map(
                    _payload,
                    packs,
                )
            }
        else:
            packs = _payload(wrapper=packs)["_ParamList"]
        adds = _payload(wrapper=source[f"{key}ShellAttackAdd"])["_DataPack"]
        for index, shell in enumerate(BALLISTIC_TYPES):
            if compressed:
                shell = f"COMP_{shell}"
                row = packs[fixed[shell]]
            else:
                row = _payload(wrapper=packs[types[shell]])
            rates = [_payload(wrapper=value) for value in row["_SkillAmmoBasicData"]]
            # The JUST bonus is indexed separately from the two distance factors.
            attack = (0, 0, skill[f"{key}AttackAdd"], _payload(wrapper=adds[index]))
            result[wp, shell] = [
                [1, 1, 0],
                *[
                    [start, end, bonus]
                    for start, end, bonus in zip(
                        rates[::2],
                        rates[1::2],
                        attack,
                        strict=True,
                    )
                ],
            ]
    return result


def _packages(*, repository, wp, ids):
    rows = repository.table(
        relative_path=f"{ACTION_DATA_RELATIVE.as_posix()}/{wp}/Shell/{wp}ShellList.user.3.json"
    )
    by_id = {row["FixedID"]: row["ShellPackage"]["ace.cShellPackage"] for row in rows}
    if len(by_id) != len(rows):
        raise ValueError(f"Duplicate FixedID in {wp}ShellList")
    return {symbol: by_id[value] for symbol, value in ids.items()}


def _gun(*, wp, params, shell, custom, skills, rapid, element):
    gun = params["PlGun"]
    light = wp == "Wp13"
    suffix = "_Light" if light else ""
    result = {
        "motion": gun["Motion_Rate_Light"] if light else 1,
        "lv": [1, gun[f"Lv2_AttackRate{suffix}"], gun[f"Lv3_AttackRate{suffix}"]],
    }
    # mcShellPlGun.getAttackRate uses the two boundaries and three rates.
    # Aim adjustment only affects the reticle, so keep raw distances here.
    start = gun[f"Critical_Begin_Dist{suffix}"]
    if start >= 0:
        result["range"] = {
            "start": start,
            "end": gun[f"Critical_End_Dist{suffix}"],
            "limit": params["MoveStraight"]["Range_Distance"],
            "rates": [
                gun[f"{prefix}Critical_AttackRate{suffix}"]
                for prefix in ("Before_", "", "After_")
            ],
            "skill": skills[wp, shell],
        }
    if not light:
        # mcShellPlGun selects customization by PlGun.ShellType
        # (SHELL_PARAM_TYPE), which compressed variants share with the base shot.
        if gun["ShellType"] in CUSTOM_FIELDS:
            result["custom"] = custom[CUSTOM_FIELDS[gun["ShellType"]]]
        if gun["IsCompress"]:
            result["compress"] = gun["Compress_AttackRate"]
        return result
    # The attachment uses neutral modifiers for every mode. The blast and
    # slash requests have their own PlGun parameters.
    if gun["ShellType"] in {"GRENADE", "SLASH"}:
        return result
    result["variable"] = gun["Motion_Rate_Variabe_Light"]
    result["kick"] = gun["MotionRateKickUpLight"]
    if rapid:
        result["rapid"] = gun["Motion_Rate_Rapid_Light"]
        result["rapidLast"] = gun["MotionRateRapidVariableLastShootLight"]
    if element:
        result["attr"] = gun["Attr_Rate_Light"]
        result["variableAttr"] = gun["Attr_Rate_Variabe_Light"]
        result["kickAttr"] = gun["AttrRateKickUpLight"]
        if rapid:
            result["rapidAttr"] = gun["Attr_Rate_Rapid_Light"]
            result["rapidLastAttr"] = gun["MotionAttrRateRapidVariableLastShootLight"]
    return result


def _ammo_records(*, catalog, names):
    groups = defaultdict(dict)
    for record in catalog.records["Ammo"]:
        for binding in catalog.bindings.get(
            record.key,
            (),
        ):
            if (
                binding.resource_role != "ammo"
                or binding.name_source != "weapon_gun_static_item_table"
            ):
                continue
            group = names["Ammo", binding.identity].internal_name
            symbol = binding.internal_name
            if symbol in groups[group]:
                raise ValueError(f"Duplicate ActionMap ammo binding: {group}/{symbol}")
            groups[group][symbol] = record, binding.condition
    return groups


def _ammo_icons(*, repository, enums, base_guids):
    items = defaultdict(list)
    for item in repository.table(relative_path=SUPPORT_FILES["item"]):
        if item["Type"] == "SHELL":
            items[item["RawName"]].append(item)

    icons = {}
    for name, guid in base_guids.items():
        matches = items[guid]
        if len(matches) != 1:
            raise ValueError(
                f"{name}: expected one SHELL in itemData for _RawName={guid}, found {len(matches)}"
            )
        item = matches[0]
        if (
            item["AddIconType"]
            or item["IconColor"] not in enums["app.ColorPreset.TYPE"]
        ):
            raise ValueError(f"Unsupported ammo icon for {name}: {item['ItemId']}")
        # The atlas uses the ordinary enum, not the fixed ID stored in itemData.
        icons[name] = {
            "cell": enums["app.IconDef.ITEM"][item["IconType"]],
            "color": item["IconColor"],
        }
    return icons


def _build_ammo(*, repository, catalog, names, base_guids):
    root = repository.root
    enums = json.loads(s=(root.parent / ENUMS_PATH.name).read_text(encoding="utf-8"))
    icons = _ammo_icons(
        repository=repository,
        enums=enums,
        base_guids=base_guids,
    )
    types = enums["app.WeaponGunDef.SHELL_TYPE"]
    conditions = status_types(enums=enums)
    skills = _ballistics(
        root=root,
        types=types,
        fixed=enums["app.WeaponGunDef.SHELL_TYPE_Fixed"],
    )
    custom = _param(
        root=root,
        name="Wp12/GlobalParam/Wp12GlobalActionParam",
    )
    weapons = {
        "Wp12": repository.table(relative_path=HEAVY_BOWGUN_PATH),
        "Wp13": repository.table(relative_path=LIGHT_BOWGUN_PATH),
    }
    packages = {
        "Wp12": _packages(
            repository=repository,
            wp="Wp12",
            ids=enums["app.WpGunShell.FixedID"],
        ),
        "Wp13": _packages(
            repository=repository,
            wp="Wp13",
            ids=enums["ace.Wp13Shell.FixedID"],
        ),
    }
    groups = _ammo_records(
        catalog=catalog,
        names=names,
    )
    order = {name: group for group, members in GROUPS.items() for name in members}
    pairs = {}
    for name in tuple(order):
        base = SHELL_TYPES.get(
            name,
            name,
        )
        if f"COMP_{base}" in types:
            other = compressed_ammo_symbol(ordinary=name)
            order[other] = "compressed"
            pairs[name] = other
            pairs[other] = name
    if groups.keys() != order.keys():
        raise ValueError(
            f"Unexpected ActionMap ammo groups: {groups.keys() ^ order.keys()}"
        )
    ammo = []
    for name, group in order.items():
        compressed = group == "compressed"
        ordinary = pairs[name] if compressed else name
        base = SHELL_TYPES.get(
            ordinary,
            ordinary,
        )
        shell = f"COMP_{base}" if compressed else base
        index = types[base]
        levels = {"Wp12": set(), "Wp13": set()}
        rapid_levels = set()
        for wp, rows in weapons.items():
            if compressed and wp == "Wp13":
                continue
            for row in rows:
                level = row["ShellLv"][index]
                if row["ShellNum"][index] <= 0 or level == "NONE":
                    continue
                value = int(SHELL_LEVELS[level])
                levels[wp].add(value)
                if wp == "Wp13" and row["IsRappid"][index]:
                    rapid_levels.add(value)
        entry = {
            "id": name,
            "group": group,
            "icon": icons[ordinary],
            "levels": sorted(levels["Wp12"] | levels["Wp13"]),
            "hits": [],
        }
        if name in pairs:
            entry["paired"] = pairs[name]
        if not compressed:
            entry["lightLevels"] = sorted(levels["Wp13"])
            entry["rapidLevels"] = sorted(rapid_levels)
        for symbol, (record, condition) in groups[name].items():
            values = record.properties
            stage = STAGES[symbol.removeprefix("COMP_")]
            hit = {
                "request": record.key.request_set_id,
                "stage": stage,
                "attack": values["_Attack"],
                "fixed": values["_FixAttack"],
                "elementRate": values["_StatusAttrRate"],
                "statusRate": values["_StatusConditionRate"],
                "stun": values["_StunDamage"],
            }
            status = fixed_status(
                values=values,
                types=conditions,
            )
            if status is not None:
                hit["fixedStatus"] = status
            if values["_AttrValue"] != 0:
                hit["element"] = values["_AttrValue"]
                hit["elementType"] = normalize(value=values["_AttackAttrFixed._Value"])
            # NORMAL_LV1 is the shared request for all levels. Only the
            # three penetrate requests select distinct collisions by level.
            if base == "PENETRATE":
                (collision,) = parse_mapping_conditions(cell=condition)
                hit["level"] = collision["ammoLevel"]
            for wp, available in levels.items():
                if not available or ("level" in hit and hit["level"] not in available):
                    continue
                package = packages[wp][symbol]
                if package["AttackCollisionID"] != hit["request"]:
                    raise ValueError(
                        f"{wp}ShellList collision mismatch for {symbol}: {record.key}"
                    )
                if not hit["attack"]:
                    continue
                path = package["MainParam"]["ace.user_data.ShellMainParam"]["path"]
                params = {
                    row["MiniParamName"]: row
                    for row in repository.table(relative_path=f"STM/{path}.3.json")
                }
                hit["heavy" if wp == "Wp12" else "light"] = _gun(
                    wp=wp,
                    params=params,
                    shell=shell,
                    custom=custom,
                    skills=skills,
                    rapid=bool(rapid_levels),
                    element="element" in hit,
                )
            entry["hits"].append(hit)
        ammo.append(entry)
    return ammo


def export_bowgun_ammo(*, output_dir, repository, text_source, catalog):
    names = mapping_representatives(catalog=catalog)
    base_guids = {
        binding.internal_name: binding.name_guid
        for binding in names.values()
        if binding.scope == "Ammo"
        and binding.resource_role == "ammo"
        and not binding.internal_name.startswith("COMP_")
        and binding.name_source == "weapon_gun_static_item_table"
    }
    ammo = _build_ammo(
        names=names,
        base_guids=base_guids,
        repository=repository,
        catalog=catalog,
    )
    player = _param(
        root=repository.root,
        name="Common/GlobalParam/PlayerGlobalParam",
    )
    path = Path(output_dir) / OUTPUT_NAME
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    path.write_text(
        data=json.dumps(
            obj={"aimRate": player["_AimRangeAdjust_Rate"], "ammo": ammo},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    export_bowgun_text(
        output_dir=output_dir,
        base_guids=base_guids,
        text_source=text_source,
        ammo=ammo,
    )
