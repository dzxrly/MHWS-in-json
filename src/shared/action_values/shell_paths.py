"""Validate published native shell paths without reading game binaries."""

from math import isfinite

_NATIVE = "native_shell_path"
_HASH = "shell_rcol_action_name_hash"
_GUNLANCE = {"NORMAL", "LONG", "WIDE"}
_ATTRIBUTES = {
    "NONE",
    "FIRE",
    "WATER",
    "ICE",
    "ELEC",
    "DRAGON",
    "POISON",
    "PARALYSE",
    "SLEEP",
    "BLAST",
}
_SHOT_MODES = {"BASIC_SHOOT", "CHARGE_SHOOT", "RS_SHOOT"}
_ARROWS = {
    "NORMAL",
    "QUICK_SHOT",
    "GOSHA",
    "GOSHA_RAPID",
    "GOSHA_RAPID_ADDITIONAL",
    "KYOKUSHA",
    "KYOKUSHA_CHILD",
    "SPECIAL",
    "SPECIAL_SHORT",
    "TWIN",
    "JUMP",
    "DASH_CLIMB",
    "MULTI_LOCKON_DERIVATION",
    "TSUGIYA",
    "TSUGIYA_BLAST",
    "STEP_TSUGIYA_MINI",
    "PARRY",
    "PARRY_GROUND_HIT",
    "EM_RIDE_TSUGIYA",
}
_AMMO = {
    "WEAK_POINT",
    "EM_RIDE_FINISH",
    "SET_BOMB",
    "CATCH",
    "WP13_BOOST",
    "WP13_PARRY",
}
DISCHARGES = {
    "SWORD_PARRY_FINISH_HIT",
    "SWORD_BOOST_SLASH_BLAST",
    "SWORD_SWITCH_FOLLOW_SLASH_BLAST",
    "SWORD_BOOST_DISCHARGE_FOLLOW_SLASH_BLAST",
    "DISCHARGE_SWITCH_FINISH_HIT",
    "DISCHARGE_SWITCH_CHARGE_FINISH_HIT_1",
    "DISCHARGE_SWITCH_CHARGE_FINISH_HIT_2",
    "SWORD_ADDITIONAL_HIT",
    "DISCHARGE_BLAST",
    "DISCHARGE_BLAST_MAX",
    "DISCHARGE_CONST_BLAST",
    "DISCHARGE_CONST_BLAST_MAX",
    "BATTLE_RIDE_DISCHARGE_BLAST",
    "DISCHARGE_BLAST_AIM_FINISH",
}
PARENT_HIT_BY_TRIGGER = {
    "enemy_hit": "parent_hit_enemy",
    "obj_hit": "parent_hit_object",
    "terrain_hit": "parent_hit_terrain",
    "ground_hit": "parent_hit_ground",
    "wall_hit": "parent_hit_wall",
    "ceiling_hit": "parent_hit_ceiling",
}
_REQUIRES = {
    "melee_hit",
    "sword_awake_active",
    "sword_add_const_shell_count_zero",
    "sword_add_const_shell_below_limit",
    "motion_phase_first",
    "motion_phase_second",
    "discharge_max",
    "discharge_normal",
    "tsugiya_armed",
    "tsugiya_homing",
    "boost_active",
    "full_special",
    "short_special",
    "riding_finish",
    "battle_riding_finish",
    "raw_scar_and_weak_point_limits",
    "raw_scar_only",
    "weak_point_only",
    *PARENT_HIT_BY_TRIGGER.values(),
}
_EXCLUDED = {
    "boost_active",
    "shell_hit",
    "enemy_die_hit",
    "disable_sword_add_hit",
    "already_created_boost_slash_shell",
    "already_created_switch_follow_shell",
    "tsugiya_armed",
    "tsugiya_homing",
}
_EXCLUSIVE = (
    {"motion_phase_first", "motion_phase_second"},
    {"discharge_max", "discharge_normal"},
    {"full_special", "short_special"},
    set(PARENT_HIT_BY_TRIGGER.values()),
    {"raw_scar_only", "weak_point_only", "raw_scar_and_weak_point_limits"},
)
_TRIGGERS = {
    "direct",
    "attack_hit_post",
    "shoot",
    "delay_shoot",
    *PARENT_HIT_BY_TRIGGER,
    "lifespan",
    "homing_hit",
    "involve_break",
    "force_delete",
    "early_blast",
    "scar_break",
    "custom",
    "ryuugeki",
    "charge_shot",
    "full_burst",
}
_PHASES = {
    "parent",
    "child",
    "blast",
    "ground_blast",
    "wall_blast",
    "ceiling_blast",
    "scar_trigger",
    "scar_hit",
    "discharge_stand",
    "discharge_const",
    "initial",
    "follow_up",
    "burst",
    "parry",
    "after_parry",
}


def _choices(*, values, allowed):
    return (
        isinstance(values, list)
        and bool(values)
        and all(isinstance(value, str) and value in allowed for value in values)
        and len(set(values)) == len(values)
    )


def _valid_gunlance(*, path):
    fields = path.keys() - {"kind", "trigger", "shellType"}
    phase = path.get("phase")
    shell = path.get("shellType")
    if shell in {"PILE_CONST", "PILE_BLAST"}:
        if path.get("requires") != ["parent_hit_enemy"]:
            return False
        if shell == "PILE_CONST":
            return (
                path["trigger"] == "enemy_hit"
                and phase == "child"
                and fields == {"phase", "requires"}
            )
        lifetime = path.get("lifetimeSeconds")
        return (
            path["trigger"] == "lifespan"
            and phase == "blast"
            and fields == {"phase", "requires", "lifetimeSeconds"}
            and type(lifetime) in (int, float)
            and isfinite(lifetime)
            and lifetime > 0
        )
    if shell not in _GUNLANCE:
        return False
    match path["trigger"]:
        case "shoot":
            return fields == {"mode"} and path["mode"] in _SHOT_MODES
        case "ryuugeki":
            return not fields
        case "charge_shot":
            if phase not in ("initial", "follow_up"):
                return False
            if fields == {"phase"}:
                return True
            req = path.get("requires")
            return (
                fields == {"phase", "requires"}
                and isinstance(req, dict)
                and req.keys() == {"weaponAttribute"}
                and _choices(
                    values=req["weaponAttribute"],
                    allowed=_ATTRIBUTES,
                )
            )
        case "full_burst":
            if phase == "burst" and fields == {"phase"}:
                return True
            flag = "excluded" if phase == "burst" else "requires"
            gates = path.get(flag)
            return (
                phase in ("burst", "parry", "after_parry")
                and fields == {"phase", flag}
                and isinstance(gates, dict)
                and gates.keys() == {"fullBurstParry"}
                and gates["fullBurstParry"] is True
            )
    return False


def _valid_path(*, path, scope):
    if path.keys() - {
        "kind",
        "trigger",
        "mode",
        "phase",
        "shellType",
        "chargeLevel",
        "lifetimeSeconds",
        "requires",
        "excluded",
        "rate",
    }:
        return False
    if any(
        not isinstance(path[key], str)
        for key in ("trigger", "mode", "phase", "shellType")
        if key in path
    ):
        return False
    trigger = path.get("trigger")
    if trigger not in _TRIGGERS or ("phase" in path and path["phase"] not in _PHASES):
        return False
    if (trigger == "ceiling_hit") != (path.get("phase") == "ceiling_blast"):
        return False
    if trigger == "direct" and len(path) == 2:
        return True
    if scope == "Wp07":
        return _valid_gunlance(path=path)
    if trigger in {"ryuugeki", "charge_shot", "full_burst"} or path.get("phase") in {
        "initial",
        "follow_up",
        "burst",
        "parry",
        "after_parry",
    }:
        return False
    if "mode" in path and path["mode"] not in ("SWORD", "AXE"):
        return False
    shell = path.get("shellType")
    if "shellType" in path and shell not in {
        "Wp08": DISCHARGES,
        "Wp11": _ARROWS,
        "Wp13": _AMMO,
    }.get(scope, ()):
        return False
    if "chargeLevel" in path:
        level = path["chargeLevel"]
        if type(level) is not int or not 1 <= level <= (3 if scope == "Wp13" else 4):
            return False
    for field in ("lifetimeSeconds", "rate"):
        if field in path:
            value = path[field]
            if type(value) not in (int, float) or value < 0 or not isfinite(value):
                return False
    if "rate" in path and (
        "chargeLevel" not in path
        or shell != "TSUGIYA_BLAST"
        or trigger not in {"homing_hit", "involve_break"}
    ):
        return False
    for field, allowed in (("requires", _REQUIRES), ("excluded", _EXCLUDED)):
        if field in path and not _choices(
            values=path[field],
            allowed=allowed,
        ):
            return False
    required = set(path.get("requires", ()))
    if trigger in PARENT_HIT_BY_TRIGGER:
        required.add(PARENT_HIT_BY_TRIGGER[trigger])
    return required.isdisjoint(path.get("excluded", ())) and all(
        len(required & group) <= 1 for group in _EXCLUSIVE
    )


def validate_shell_paths(*, relation, conditions, where):
    """Match the public alternatives to their per-emission evidence before grouping."""
    paths = [item for item in conditions if item.get("kind") == "shell_path"]
    methods = relation["resolutionMethods"]
    items = relation.get("shellEvidence", [])
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise ValueError(f"{where}.shellEvidence must be an object array")
    if _NATIVE not in methods:
        if paths or any(
            "nativePath" in item or item.get("nameResolution") == _NATIVE
            for item in items
        ):
            raise ValueError(f"{where} shell_path without {_NATIVE}")
        return
    if not paths or not items or "actionIdentity" not in relation:
        raise ValueError(
            f"{where} {_NATIVE} requires an action, shellEvidence and shell_path conditions"
        )
    identity = relation["actionIdentity"]
    scope = (
        identity.split(":")[1]
        if isinstance(identity, str) and identity.count(":") == 2
        else ""
    )
    if not scope or (
        relation["scope"] != scope
        and not (relation["scope"] == "Ammo" and scope in {"Wp12", "Wp13"})
    ):
        raise ValueError(f"{where} inconsistent native action scope")
    rcol = relation["rcol"].replace("\\", "/").rsplit(".", 2)[0].casefold()
    selections = []
    for path in paths:
        if not _valid_path(
            path=path,
            scope=scope,
        ):
            raise ValueError(f"{where} invalid shell_path {path!r}")
        # The same selection cannot carry two different rates or lifetimes.
        selection = {
            key: value
            for key, value in path.items()
            if key not in ("rate", "lifetimeSeconds")
        }
        for gate in ("requires", "excluded"):
            if isinstance(selection.get(gate), list):
                selection[gate] = sorted(selection[gate])
        if selection in selections:
            raise ValueError(f"{where} repeated or conflicting shell_path {path!r}")
        selections.append(selection)
    union = []
    confidence = "proven"
    for i, item in enumerate(items):
        location = f"{where}.shellEvidence[{i}]"
        if (
            item.get("nameResolution") == _HASH
            and "nativePath" not in item
            and "conditions" not in item
        ):
            continue
        native = item.get("nativePath")
        if item.get("nameResolution") != _NATIVE or not isinstance(native, dict):
            raise ValueError(f"{location} missing nativePath")
        owner = native.get("actionClass")
        proof = native.get("evidence")
        if not (
            native.keys() == {"actionClass", "confidence", "evidence"}
            and native["confidence"] in ("proven", "derived")
            and isinstance(owner, str)
            and owner.startswith("app.")
            and not any(c.isspace() for c in owner)
            and owner.rpartition(".")[2]
            and isinstance(proof, dict)
            and proof
            and (
                identity == f"class:{scope}:{owner}"
                or (
                    type(relation.get("actionGuideId")) is int
                    and identity == f"guide:{scope}:{relation['actionGuideId']}"
                )
            )
        ):
            raise ValueError(f"{location} invalid native action or evidence")
        if native["confidence"] == "derived":
            confidence = "derived"
        resource = item.get("rcolResourcePath")
        traversal = item.get("prefabTraversal")
        archives = item.get("prefabArchivePaths")
        if not (
            item.get("sourceScope") == scope
            and isinstance(item.get("fixedName"), str)
            and isinstance(traversal, list)
            and traversal
            and isinstance(archives, list)
            and len(archives) == len(traversal)
            and all(
                isinstance(part, str) and part.strip() for part in traversal + archives
            )
            and type(item.get("entryIndex")) is int
            and item["entryIndex"] >= 0
            and isinstance(item.get("shellListPath"), str)
            and item["shellListPath"].strip()
            and isinstance(item.get("prefabPath"), str)
            and item["prefabPath"].strip()
            and type(item.get("fixedId")) is int
            and type(item.get("collisionId")) is int
            and item["collisionId"] >= 0
            and item["collisionId"] == relation.get("requestSetId")
            and isinstance(resource, str)
            and resource.replace("\\", "/")
            .casefold()
            .split("gamedesign/player/actiondata/")[-1]
            == rcol
        ):
            raise ValueError(f"{location} inconsistent shell entry or collision target")
        bound = item.get("conditions")
        if not isinstance(bound, list) or not bound:
            raise ValueError(f"{location} missing path conditions")
        for j, path in enumerate(bound):
            if (
                not (
                    isinstance(path, dict)
                    and path.get("kind") == "shell_path"
                    and _valid_path(
                        path=path,
                        scope=scope,
                    )
                )
                or path in bound[:j]
            ):
                raise ValueError(f"{location} invalid or repeated shell_path {path!r}")
            if path not in union:
                union.append(path)
    if relation.get("confidence") != confidence:
        raise ValueError(f"{where} native shell paths require confidence={confidence}")
    if len(paths) != len(union) or any(path not in paths for path in union):
        raise ValueError(
            f"{where} shell_path conditions differ from the native evidence"
        )
