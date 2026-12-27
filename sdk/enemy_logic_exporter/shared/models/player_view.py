"""Compile reviewed graph semantics into JSON for a player-facing path reader.

No control-flow edge is inferred here. Calls and their saved return positions
remain explicit, and inputs describe one selection snapshot, not a game loop.
"""

from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from ..logic.values import enum_number, scalar
from ..logic.predicates import RuleRegistry
from ..logic.expressions import expression_unknown
from ..logic.weights import candidate_node_id
from ..logic.monster_rules import hooks, rule_kind
from ..resources.action_names import CLASS_EXPLANATIONS
from sdk.progress import track
from ..config import (
    BAD_CONDITION_LABELS,
    BITS_SEPARATOR,
    CURRENT_RANK_LABELS,
    ENEMY_TARGET_STATUS,
    EXISTS_SUFFIX,
    REFERENCE_PREFIXES,
    RELATION_PREFIX,
    HUNTER_STATUS_LABELS,
    SLOT_GROUPS,
    STATE_SIGN_LABELS,
    UNFAIR_ACTIVE_FIELD,
    UNFAIR_ROUTINE_COMMAND,
)

UNATTACHED_GROUP = "接入位置待核查的局部分支"
# app.TARGET_ACCESS_KEY.CATEGORY values compared by target checks.
TARGET_KEY_CATEGORIES = {
    0: "玩家",
    1: "怪物",
    2: "随从",
    3: "PORTER",
    4: "GIMMICK",
    5: "NPC",
}
# Validity preconditions that hold whenever this monster is fighting the player
# it targets; they are scenario inputs, never hidden assumptions.
SCENARIO_GUARDS = {
    "enemy_command_work_valid": "怪物的行为表命令上下文有效",
    "self_target_context_valid": "怪物的目标模块有效",
    "selected_hunter_context_valid": "当前目标玩家的角色有效",
    "selected_hunter_lookup_found": "能查到当前目标玩家",
    "selected_hunter_character_valid": "当前目标玩家的角色有效",
    "self_extend_valid": "怪物自身的专用扩展对象有效",
    "selected_enemy_context_ready": "目标为怪物时，其 Context 已完成初始化",
}


def field_path_label(path):
    """ "Lead.<Egg>k__BackingField._IsTargetUnfiar" -> "Lead.Egg.IsTargetUnfiar"."""
    return ".".join(
        part.replace("k__BackingField", "").strip("<>_") or part
        for part in path.split(".")
    )


# Runtime keys that name a monster field (x64 and pseudo-C field formulas).
FIELD_KEY_PREFIXES = ("extend:", "context:", *REFERENCE_PREFIXES)
RELATION_SYMBOLS = {"eq": "=", "ne": "≠", "lt": "<", "le": "≤", "gt": ">", "ge": "≥"}


def field_label(key):
    """Label of a field key: its owner, the field path, and what is tested.

    "context:Area._Route._items[Target.CurrentIndex-1].Attributes&0x400"
    -> "怪物状态 Area.Route.items[Target.CurrentIndex-1].Attributes 含掩码 0x400 中的位".
    """
    path, exists = key, key.endswith(EXISTS_SUFFIX)
    if exists:
        # A null check of an object field (x64 recognizer).
        path = key[: -len(EXISTS_SUFFIX)]
    path, _, mask = path.partition(BITS_SEPARATOR)
    if path.startswith(REFERENCE_PREFIXES):
        label = reference_label(path)
    elif path.startswith("extend:"):
        label = "专用状态 " + extend_field_label(path)
    else:
        label = "怪物状态 " + field_path_label(path.split(":", 1)[1])
    if mask:
        label += f" 含掩码 {mask} 中的位"
    return label + (" 对象存在" if exists else "")


def reference_label(key):
    """Label of a field read through another enemy or the own squad.

    "ref0:squad:context:Group._LeaderKey/<Context>k__BackingField._Em.Life._X"
    -> "本怪物所在小队 LeaderKey 指向的怪物：Context.Em.Life.X".
    """
    root, _, rest = key.partition("/")
    label = reference_root_label(root)
    return label + ("：" + field_path_label(rest) if rest else "")


def reference_root_label(root):
    if root.startswith(("ref0:", "ref1:")):
        return reference_root_label(root[len("ref0:") :]) + " 指向的怪物"
    match = re.fullmatch(r"squad:context:[^.]+(?:\.(.*))?", root)
    if match:
        return "本怪物所在小队" + (" " + field_path_label(match[1]) if match[1] else "")
    if root.startswith("extend:"):
        return "专用状态 " + extend_field_label(root)
    return "本怪物 " + field_path_label(root.split(":", 1)[-1])


def extend_field_label(key):
    """ "extend:app.cEm0082_00Extend.<IsTengen>k__BackingField" -> "IsTengen".

    A field path after the Extend type keeps every part:
    "extend:app.cEm0158_00Extend._FireTimer._IsTimeOut" -> "FireTimer.IsTimeOut".
    """

    match = re.match(r"extend:app\.[^.]*Extend\.(.+)$", key)
    return field_path_label(match[1] if match else key.rsplit(".", 1)[-1])


# Facts of a solo (or host) player fighting this monster in ordinary combat.
# Each is a scenario input with a stated meaning, never a silent assumption.
SCENARIO_FACTS = {
    "btable_request_action_mask": "行为表动作请求未被屏蔽",
    "request_actor_net_info_exists": "单人游戏或本机为主机（动作请求不经网络转交）",
}
# CheckStatus.execute_AIState: resource AI_TYPE -> app.EnemyDef.AI_STATE_ID.
AI_STATE_SELECTORS = {0: 1, 1: 2, 2: 3, 3: 6, 9: 7, 11: 4, 13: 10}
# These AI_TYPE selectors read AIStateManager._NextAIInterruptID or
# _ExistInterruptResult[id] instead: resource AI_TYPE -> AI_INTERRUPT_ID.
AI_INTERRUPT_SELECTORS = {5: 5, 7: 24, 8: 25, 14: 14}
AI_INTERRUPT_LABELS = {5: "诱导", 14: "骑乘", 24: "登场", 25: "退场"}
# Field formulas can read these scenario values before a status check registers
# the corresponding input, or without any such check in the monster's tables.
AI_INTERRUPT_FIELDS = {
    "ai_interrupt_next": dict(
        label="待处理的 AI 中断",
        options=[
            dict(
                label="无",
                value=-1,
            ),
            *(
                dict(
                    label=label,
                    value=key,
                )
                for key, label in AI_INTERRUPT_LABELS.items()
            ),
        ],
    ),
    **{
        f"ai_interrupt_exists:{key}": dict(label=f"{label}中断已存在")
        for key, label in AI_INTERRUPT_LABELS.items()
    },
}
SCENARIO_VALUES = dict(
    btable_request_action_mask=False,
    request_actor_net_info_exists=False,
    ai_state_current=2,
    ai_state_pending=-1,
    ai_interrupt_next=-1,
    **{f"ai_interrupt_exists:{i}": False for i in AI_INTERRUPT_SELECTORS.values()},
)
# CheckStatus.execute_StandState: a unique state overrides an extra state,
# which overrides the common stand state; one input holds the effective layer.
POSTURE_LAYERS = {0: "common", 1: "extra", 2: "unique"}
POSTURE_NAMES = {
    "common": {0: "地面", 1: "飞行", 2: "墙面"},
    "extra": {0: "潜地", 1: "天花板", 2: "柱子", 3: "游泳"},
}
# CheckStatus.execute_StandState: the unique layer wins over the extra layer,
# which wins over the common stand state.
POSTURE_HINT = (
    "游戏按优先级合成当前姿态：怪物处于本怪物专用的状态时，以专用状态为准；"
    "没有专用状态时，看潜地、天花板等额外状态；两者都没有时，才是地面、飞行等普通站立状态。"
    "标有“专用姿态”的选项是本怪物独有的状态，按游戏内部枚举名显示。"
)
# Fields read through another enemy (found by a TARGET_ACCESS_KEY field) or
# through the monster's own squad; see native_formula.REFERENCE_LOOKUPS.
REFERENCE_HINT = (
    "这是另一只怪物或本怪物所在小队的内部字段：游戏先用 TargetAccessKeyUtil.getEnemyManageInfo"
    "（按键查找怪物）或 EnemyManager.findSquad（查找所在小队）找到对象，再读取该字段。"
    "没有官方中文名，按原字段名显示。"
)
# Hints for inputs whose label has to keep an internal name or number.
INPUT_HINTS = {
    "self_current_stage_no": "地图编号取自游戏内部字段 Area._CurrentStageNo，选项使用 ST 代号。",
    "self_current_area_no": "区域编号是各地图的合集，请按所选地图填写实际区域。",
    "selected_hunter_action_attr:29": "TARZAN_ATTACH（第 29 位）标记特定的绳索悬挂或摆荡动作。仅使用钩索不一定满足条件。",
    "unfair_voxel_first_nav_attr:10": "AI_MAP_ANIMAL_ONLY（第 10 位）表示该处仅供动物通行。怪物自身分类为 ANIMAL 时，跳过这项检查。",
    "unfair_voxel_second_nav_attr:27": "AI_MAP_ANIMAL_TRAIL（第 27 位）表示该处是兽道。第二次导航查询找到匹配点时才检查这项标记。",
    "self_hostility": "游戏内部字段 Hostility.IsHostility。",
    "self_state_sign": "怪物内部的状态信号（StateSign），同一时刻只有一个。",
    "ai_interrupt_next": "已经请求、尚未切换过去的 AI 中断。",
    "gimmick_reaction_type": "选项为游戏内部的机关类型枚举名。",
    "distance_horizontal": "游戏内的判断值，与米的换算尚未确认。",
    "distance_3d": "游戏内的判断值，与米的换算尚未确认。",
}
INPUT_HINT_PREFIXES = {
    "context:": "游戏内部字段 cEnemyContext.{path}，没有官方中文名，按原字段名显示。",
    "extend:": "本怪物专用数据 {type} 的字段 {path}，没有官方中文名，按原字段名显示。",
    "unique_level:": "本怪物专用等级值的类别，按游戏内部枚举名显示。",
    "destination_found:": "括号内是移动目的地类别的内部枚举名；表示在当前场景中能否找到这一类目的地。",
    "ai_interrupt_exists:": "该中断已经生成、正在等待处理。",
    "ref0:": REFERENCE_HINT,
    "ref1:": REFERENCE_HINT,
    "squad:": REFERENCE_HINT,
    RELATION_PREFIX: (
        "游戏代码直接比较本怪物的两个内部字段（可能带一个常数），按比较结果分支；"
        "字段没有官方中文名，按原字段名显示。"
    ),
}
# Extra notes for field keys that the x64 recognizer spells in its own way.
FIELD_KEY_NOTES = (
    (
        re.escape(BITS_SEPARATOR) + "0x",
        "游戏代码用掩码检查该字段的若干位，任一位为 1 即成立。",
    ),
    (
        r"\(\)",
        "带括号的是虚方法：游戏按对象的实际类型调用，各个实现都直接返回固定值，"
        "因此它的结果等于对象类型对应的值。",
    ),
    (r"\[[^\]]*\.[^\]]*\]", "方括号内是数组下标，取自另一个字段（可能加减常数）。"),
)


def input_hints(inputs):
    """Explain the inputs whose labels keep an internal name or number."""
    for key, field in inputs.items():
        if field.get("hint"):
            continue
        hint = INPUT_HINTS.get(key)
        for prefix, text in INPUT_HINT_PREFIXES.items():
            if hint is None and key.startswith(prefix):
                rest = key[len(prefix) :].removesuffix(EXISTS_SUFFIX)
                owner, _, path = rest.partition("Extend.")
                hint = text.format(
                    path=rest if prefix == "context:" else path,
                    type=owner + "Extend",
                )
        if hint and key.startswith(FIELD_KEY_PREFIXES):
            hint += "".join(
                note for pattern, note in FIELD_KEY_NOTES if re.search(pattern, key)
            )
        if hint:
            field["hint"] = hint


# Reviewed checks over live scene or part state; players see one input each.
SCENE_INPUTS = {
    "cCheckDestinationRelation": "destination_relation",
    "cCheckOccludedToDest": "target_occluded",
    "cCheckBreakParts": "break_parts",
    "cCheckRise": "terrain_rise",
    "cCheckTerrainToDestination": "terrain_to_destination",
}
HIDDEN_GUARDS = {"ordinary_combat_snapshot", *SCENARIO_GUARDS, *SCENARIO_FACTS}


def ref(table, node):
    return f"{table}/{node}"


def technical_action_name(action):
    """The ActionID class name, told apart from its other parameter sets.

    The resources name no action in Chinese and no branched parameter set, so
    a branched set is numbered by its position in ``_BranchedParamsList``.
    """
    parts = [action["actionClass"]]
    if action.get("parameterClass", action["actionClass"]) != action["actionClass"]:
        parts.append("参数类 " + action["parameterClass"])
    if action.get("parameterSelection") == "branched":
        index = action["parameterBodyPointer"].rsplit("/", 1)[-1]
        parts.append(f"分支参数 {int(index) + 1}")
    return " · ".join(parts)


def action_key(action):
    return (action["source"], action["actionGuid"], action["parameterVariantGuid"])


def technical_action_names(graph):
    """One distinct technical name per action identity of this monster.

    A variant may request actions from another monster's ActionID table, and
    an ActionID table may list one class twice; both are spelled out.
    """
    own = graph.get("enemyId", "")[: len("EM0000_00")].casefold()
    names = {}
    for table in graph["tables"]:
        for node in table["nodes"]:
            if node["kind"] == "action":
                action = node["action"]
                name = technical_action_name(action)
                owner = action["source"].rsplit("/", 1)[-1].split("_ActionID")[0]
                if owner.casefold() != own:
                    name += f" · {owner} 动作表"
                names[action_key(action)] = name
    counts = Counter(names.values())
    return {
        key: name if counts[name] == 1 else f"{name} · {key[1][:8]}"
        for key, name in names.items()
    }


def unknown(reason):
    return dict(op="unknown", reason=reason)


def missing_state():
    """A verified rule whose runtime state binding is not available."""
    return unknown("此处需要额外的战斗状态或计时器信息")


def comparison(key, operator, value):
    return dict(op="compare", key=key, operator=operator, value=value)


def unfair_intervals(*, field, threshold, separate_equal):
    """Keep the actual numeric domains when offering the ST103 comparisons."""
    ranges = [("<", field["min"], threshold, True, False)]
    if separate_equal:
        ranges.append(("=", threshold, threshold, True, True))
    ranges.append(
        (
            ">" if separate_equal else "≥",
            threshold,
            field["max"],
            not separate_equal,
            field["max"] is not None,
        )
    )
    return [
        {
            "label": f"{symbol} {threshold:g}",
            "value": {
                "min": lower,
                "max": upper,
                "minClosed": lower_closed,
                "maxClosed": upper_closed,
            },
        }
        for symbol, lower, upper, lower_closed, upper_closed in ranges
    ]


def distance_intervals(thresholds, *, maximum=None, unit="游戏距离值"):
    """Partition at exact boundaries; equality is never absorbed into a band."""
    points = sorted({0.0, *(float(v) for v in thresholds if v >= 0)})
    if maximum is not None:
        points = sorted({*points, float(maximum)})
    result = []
    for index, point in enumerate(points):
        result.append(
            dict(
                id=f"point:{point:g}",
                label=f"恰好 {point:g}",
                value=dict(min=point, max=point, minClosed=True, maxClosed=True),
            )
        )
        end = points[index + 1] if index + 1 < len(points) else maximum
        if end is None or end > point:
            result.append(
                dict(
                    id=f"band:{point:g}:{end}",
                    label=(
                        f"{point:g} ～ {end:g}（不含边界）"
                        if end is not None
                        else f"大于 {point:g}"
                    ),
                    value=dict(min=point, max=end, minClosed=False, maxClosed=False),
                )
            )
    return dict(unit=unit, options=result)


# Lowest finite bound of a signed input's first band; the browser engine
# compares bands with finite minima only.
SIGNED_FLOOR = -1e6


def signed_intervals(thresholds, *, unit="游戏距离值"):
    """Like distance_intervals, over negative and positive boundaries."""
    points = sorted({0.0, *(float(v) for v in thresholds)})
    result = [
        dict(
            id=f"band:below:{points[0]:g}",
            label=f"小于 {points[0]:g}",
            value=dict(
                min=SIGNED_FLOOR, max=points[0], minClosed=True, maxClosed=False
            ),
        )
    ]
    for index, point in enumerate(points):
        result.append(
            dict(
                id=f"point:{point:g}",
                label=f"恰好 {point:g}",
                value=dict(min=point, max=point, minClosed=True, maxClosed=True),
            )
        )
        end = points[index + 1] if index + 1 < len(points) else None
        result.append(
            dict(
                id=f"band:{point:g}:{end}",
                label=(
                    f"{point:g} ～ {end:g}（不含边界）"
                    if end is not None
                    else f"大于 {point:g}"
                ),
                value=dict(min=point, max=end, minClosed=False, maxClosed=False),
            )
        )
    return dict(unit=unit, options=result)


# cCheckDistance axes other than XZ, measured from the monster itself.
DISTANCE_3D = "distance_3d"
HEIGHT_DIFFERENCE = "height_difference"
DISTANCE_KEYS = ("distance_horizontal", DISTANCE_3D, HEIGHT_DIFFERENCE)


class PlayerCompiler:
    def __init__(self, graph):
        self.graph = graph
        self.inputs = {}
        self.input_definitions = {}
        self.history_tables = {
            table["tableGuid"]
            for table in graph["tables"]
            if any(
                node.get("effect") == "write_table_history" for node in table["nodes"]
            )
        }
        self.thresholds = {}
        self.timers = graph.get("variableCatalog", {})
        self.extend_enums = {
            (
                f"context:{leaf['contextField']}"
                if leaf.get("kind") == "context_field"
                else f"extend:{leaf['contextType']}.{leaf['contextField']}"
            ): dict(leaf.get("enumValues") or {})
            for leaf in graph.get("leafRules", {}).values()
            if leaf.get("kind") != "formula"
        }
        for leaf in graph.get("leafRules", {}).values():
            for key, names in (leaf.get("inputEnums") or {}).items():
                self.extend_enums.setdefault(key, {}).update(names)
        # Enum names declared by monster-module condition recipes.
        for table in graph["tables"]:
            for node in table["nodes"]:
                for key, definition in node.get("inputDefinitions", {}).items():
                    self.input_definitions[key] = dict(definition)
                for key, names in (node.get("inputEnums") or {}).items():
                    self.extend_enums.setdefault(key, {}).update(names)
        self.rules = {r["commandType"]: r for r in graph["rules"]["rules"]}
        self.technical_names = technical_action_names(graph)
        self.stand_states = graph.get("standStates", {})
        self.unique_levels = {
            leaf["category"]: leaf.get("categoryName")
            for leaf in graph.get("leafRules", {}).values()
            if leaf.get("kind") == "unique_leveled_value"
        }
        # Enemy enum value -> ID name, as spelled by cCheckSelfType resources.
        self.enemy_names = {}
        # EM ID -> official monster name from EnemyText messages.
        self.enemy_display = dict(graph.get("enemyNames") or {})
        # Destination result conditions -> the cSetDest resource argument.
        self.destinations = {}
        self.table = None
        for table in graph["tables"]:
            for node in table["nodes"]:
                arg = node.get("argument") or {}
                for holder in (arg.get("Enemy") or {}).values():
                    match = re.match(
                        r"\[(-?\d+)\] (EM\d{4}_\d{2}_\d)$", str(holder.get("_EditArg"))
                    )
                    if match:
                        self.enemy_names[int(match[1])] = match[2]
                if node.get("effect") == "set_destination" and node.get("next"):
                    self.destinations[(table["tableGuid"], node["next"])] = arg

    def posture(self, layer, value):
        """The effective-posture input value of one stand-state check."""
        name = POSTURE_LAYERS[layer]
        raw = next(
            (n for n, v in self.stand_states.get(name, {}).items() if v == value), None
        )
        label = POSTURE_NAMES.get(name, {}).get(value)
        if label is None:
            label = ("专用姿态 " if name == "unique" else "") + (raw or str(value))
        option = dict(label=label, value=f"{name}:{value}")
        field = self.inputs.setdefault(
            "posture", dict(label="当前姿态", hint=POSTURE_HINT, options=[])
        )
        if option not in field["options"]:
            field["options"].append(option)
        return comparison("posture", "eq", option["value"])

    def boolean(self, key, label):
        self.inputs.setdefault(
            key,
            dict(
                label=label,
                options=[dict(label="是", value=True), dict(label="否", value=False)],
            ),
        )
        return comparison(key, "eq", True)

    def choices(self, key, label, options):
        self.inputs.setdefault(key, dict(label=label, options=options))

    def variable_name(self, guid):
        """The resource's export name, else the GUID prefix that tells inputs apart."""
        return self.timers.get(guid, {}).get("name") or guid[:8]

    def variable_hint(self, guid):
        record = self.timers.get(guid, {})
        kind = dict(timer="计时器", float="浮点变量", bool="布尔变量").get(
            record.get("kind"), "变量"
        )
        parts = [f"行为表{kind}，GUID {guid}。"]
        if not record.get("name"):
            parts.append("资源没有给它命名，标签用 GUID 前 8 位区分。")
        default = record.get("default")
        if isinstance(default, bool):
            parts.append(f"初始值为{'是' if default else '否'}。")
        elif isinstance(default, (int, float)):
            parts.append(f"初始值 {default:g}。")
        if record.get("life"):
            parts.append(f"生命周期 {record['life']}。")
        if record.get("kind") == "timer":
            parts.append("计时的时间单位尚未核实。")
        return "".join(parts)

    def predicate(self, predicate):
        if predicate.get("status") != "verified":
            return unknown("此条件的判断方式尚未核实")
        kind, values = predicate.get("kind"), predicate.get("values", {})
        handler = rule_kind(kind)
        if handler is not None:
            # Monster-specific kinds are compiled by their own monster module.
            return handler["compile"](self, predicate, values)
        if kind == "eat_height":
            # cCheckEatDistance: the same h = target.y - self.y as distance axis 2,
            # against the monster's PredatorParam.CancelEatTrapMeatHeight.
            rule = self.rules[predicate["commandType"]]
            modifiers = rule.get("distanceModifiers", {})
            states = modifiers.get("aiStateEnum", {})
            if states.get("COMBAT") == modifiers.get("triggerAIState") or not modifiers:
                return unknown("普通战斗的距离修正尚未核实")
            threshold = (
                float(values["threshold"]) * modifiers["defaultScale"]
                + modifiers["defaultOffset"]
            )
            key = HEIGHT_DIFFERENCE
            self.inputs.setdefault(
                key,
                dict(
                    label="玩家相对怪物的高度差",
                    hint="玩家比怪物高时为正数，比怪物低时为负数。",
                    signed=True,
                ),
            )
            mode = rule["heightCompare"].get(str(enum_number(values["height"])))
            self.thresholds.setdefault(key, set()).update({threshold, -threshold})
            test = {
                "abs_gt": dict(
                    op="any",
                    items=[
                        comparison(key, "gt", threshold),
                        comparison(key, "lt", -threshold),
                    ],
                ),
                "gt": comparison(key, "gt", threshold),
                "neg_gt": comparison(key, "lt", -threshold),
                "abs_le": dict(
                    op="all",
                    items=[
                        comparison(key, "ge", -threshold),
                        comparison(key, "le", threshold),
                    ],
                ),
            }.get(mode)
            if test is None:
                # Native: a height type above 3 returns false.
                return dict(op="any", items=[])
            return dict(
                op="all",
                items=[comparison("ordinary_combat_snapshot", "eq", True), test],
            )
        if kind == "distance":
            axis, base = enum_number(values["axis"]), enum_number(values["base"])
            if base != 0 or axis not in (0, 1, 2):
                return unknown("此处还需要高度、空间距离或小队中心位置")
            modifiers = self.rules[predicate["commandType"]].get(
                "distanceModifiers", {}
            )
            states = modifiers.get("aiStateEnum", {})
            if states.get("COMBAT") == modifiers.get("triggerAIState") or not modifiers:
                return unknown("普通战斗的距离修正尚未核实")
            threshold = (
                float(values["threshold"]) * modifiers["defaultScale"]
                + modifiers["defaultOffset"]
            )
            if axis == 2:
                # Y: height = target.y - self.y; HIGH h > t, LOW -h > t,
                # IN_SIDE |h| < t (cCheckDistance.onExecute).
                key = HEIGHT_DIFFERENCE
                self.inputs.setdefault(
                    key,
                    dict(
                        label="玩家相对怪物的高度差",
                        hint="玩家比怪物高时为正数，比怪物低时为负数。",
                        signed=True,
                    ),
                )
                height = enum_number(values["height"])
                if height not in (0, 1, 2):
                    return unknown("此高度比较尚未支持")
                bounds = {0: (threshold,), 1: (-threshold,)}.get(
                    height, (-threshold, threshold)
                )
                self.thresholds.setdefault(key, set()).update(bounds)
                test = {
                    0: comparison(key, "gt", threshold),
                    1: comparison(key, "lt", -threshold),
                    2: dict(
                        op="all",
                        items=[
                            comparison(key, "gt", -threshold),
                            comparison(key, "lt", threshold),
                        ],
                    ),
                }[height]
                return dict(
                    op="all",
                    items=[comparison("ordinary_combat_snapshot", "eq", True), test],
                )
            key = "distance_horizontal"
            if axis == 1:
                key = DISTANCE_3D
                self.inputs.setdefault(key, dict(label="玩家与怪物的三维距离"))
            self.thresholds.setdefault(key, set()).add(threshold)
            operator = "lt" if enum_number(values["compare"]) == 0 else "gt"
            if enum_number(values["compare"]) not in (0, 1):
                return unknown("此距离比较尚未支持")
            return dict(
                op="all",
                items=[
                    comparison("ordinary_combat_snapshot", "eq", True),
                    comparison(key, operator, threshold),
                ],
            )
        if kind == "angle":
            if enum_number(values["option"]) or enum_number(values["option2"]):
                return unknown("此角度使用尚未核实的特殊判断")
            direction = {0: "前方", 1: "左方", 2: "右方", 3: "后方"}.get(
                enum_number(values["base"])
            )
            if direction is None:
                return unknown("此角度基准尚未核实")
            key = "angle_" + str(enum_number(values["base"]))
            threshold = float(values["width"]) / 2
            self.thresholds.setdefault(key, set()).add(threshold)
            self.inputs.setdefault(
                key, dict(label=f"目标相对{direction}的夹角", angle=True)
            )
            return comparison(key, "le", threshold)
        if kind == "self_status":
            category = enum_number(values["category"])
            if category == 3:
                status = enum_number(scalar(predicate["argument"]["Status"]))
                selected = {
                    0: ("angry", "愤怒状态"),
                    1: ("tired", "疲劳状态"),
                    3: ("depletion", "力竭状态"),
                }.get(status)
                if selected:
                    return self.boolean(*selected)
            if category == 1:
                holder = values["stand"]
                layer = enum_number(holder["STRUCT__Value_Type"])
                if (
                    layer in POSTURE_LAYERS
                    and type(holder["STRUCT__Value_Value"]) is int
                ):
                    # cCheckSelfStatus passes isSelf=true, which the unique layer requires.
                    return self.posture(layer, holder["STRUCT__Value_Value"])
            if category == 5:
                selector = enum_number(values["ai"])
                interrupt = AI_INTERRUPT_SELECTORS.get(selector)
                if interrupt is not None:
                    self.inputs.setdefault(
                        "ai_interrupt_next",
                        deepcopy(AI_INTERRUPT_FIELDS["ai_interrupt_next"]),
                    )
                    exists = f"ai_interrupt_exists:{interrupt}"
                    existing = self.boolean(
                        key=exists,
                        label=AI_INTERRUPT_FIELDS[exists]["label"],
                    )
                    return dict(
                        op="any",
                        items=[
                            comparison(
                                key="ai_interrupt_next",
                                operator="eq",
                                value=interrupt,
                            ),
                            existing,
                        ],
                    )
                target = AI_STATE_SELECTORS.get(selector)
                if target is not None:
                    return dict(
                        op="any",
                        items=[
                            comparison("ai_state_current", "eq", target),
                            comparison("ai_state_pending", "eq", target),
                        ],
                    )
            if category == 15:
                # execute: cEnemyContext.Hostility.<IsHostility>k__BackingField.
                return self.boolean("self_hostility", "怪物处于敌对状态")
            if category == 17:
                # execute_GroundMaterial: ground material queried below the monster.
                material = scalar(predicate["argument"]["GroundMaterial"])
                name = str(material).split("] ", 1)[-1]
                return self.boolean(
                    f"self_ground_material:{name}", f"怪物脚下的地面材质为 {name}"
                )
            if category == 18:
                # execute: EnemyUtil.IsArenaQuest on this monster's manage info.
                return self.boolean("arena_quest", "当前任务是竞技场任务")
            if category == 4:
                self.inputs.setdefault(
                    "health_percent",
                    dict(label="生命值百分比", number=True, min=0, max=100, unit="%"),
                )
                return comparison("health_percent", "le", float(values["health"]))
        if kind == "unique_state" and predicate.get("contextBinding"):
            # A verified monster rule that is plain equality of one Extend field.
            key, _ = self.context_field(predicate["contextBinding"])
            return self.context_option(key, enum_number(values["value"]))
        if kind == "variable_bool":
            guid = str(values["variable"])
            key = "variable:" + guid
            self.inputs.setdefault(
                key,
                dict(
                    label="行为表布尔变量 " + self.variable_name(guid),
                    hint=self.variable_hint(guid),
                    group="variable",
                    options=[
                        dict(label="是", value=True),
                        dict(label="否", value=False),
                    ],
                ),
            )
            expected = values["value"]
            if type(expected) is not bool:
                return unknown("布尔变量的期望值不是布尔值")
            return comparison(key, "eq", expected)
        if kind == "variable_float":
            guid = str(values["variable"])
            key = "float:" + guid
            self.inputs.setdefault(
                key,
                dict(
                    label="行为表浮点变量 " + self.variable_name(guid),
                    hint=self.variable_hint(guid),
                    group="variable",
                    unit="数值",
                ),
            )
            compare, target = enum_number(values["compare"]), float(values["value"])
            # BTableUtil.checkCompare(float): EQUAL/NOT_EQUAL use |v - t| < tolerance.
            tolerance = self.rules[predicate["commandType"]]["equalityTolerance"]
            if compare in (0, 1):
                low, high = target - tolerance, target + tolerance
                self.thresholds.setdefault(key, set()).update({low, high})
                equal = dict(
                    op="all",
                    items=[comparison(key, "gt", low), comparison(key, "lt", high)],
                )
                return equal if compare == 0 else dict(op="not", item=equal)
            operator = {2: "gt", 3: "lt", 4: "ge", 5: "le"}.get(compare)
            if operator is None:
                return unknown("不支持的浮点比较方式")
            self.thresholds.setdefault(key, set()).add(target)
            return comparison(key, operator, target)
        if kind == "timer":
            guid = str(values["variable"])
            self.inputs.setdefault(
                "timer:" + guid,
                dict(
                    label=f"计时器 {self.variable_name(guid)} 已到期",
                    hint=self.variable_hint(guid),
                    group="timer",
                    options=[
                        dict(label="是", value=True),
                        dict(label="否", value=False),
                    ],
                ),
            )
            return comparison("timer:" + guid, "eq", True)
        return missing_state()

    def context_field(self, binding):
        """The "专用状态 <字段>" input of one verified Extend field binding."""
        key = f"extend:{binding['type']}.{binding['field']}"
        label = "专用状态 " + extend_field_label(key)
        self.inputs.setdefault(key, dict(label=label, options=[]))
        return key, label

    def context_option(self, key, value):
        """Equality with one listed value of a context_field input."""
        entry = dict(label=str(value), value=value)
        if entry not in self.inputs[key]["options"]:
            self.inputs[key]["options"].append(entry)
        return comparison(key, "eq", value)

    def expression(self, expression):
        kind = expression["kind"]
        if kind == "table_history_interval":
            for role in ("maxKey", "minKey"):
                key = expression[role]
                self.inputs.setdefault(key, dict(self.input_definitions[key]))
            return dict(
                op=kind,
                **{
                    key: expression[key]
                    for key in ("drawKey", "maxKey", "minKey", "modulus", "threshold")
                },
            )
        if kind == "predicate":
            return self.predicate(expression["predicate"])
        if kind == "constant":
            # Decided for this node's resource argument (instantiated formula).
            return dict(op="all" if expression["value"] else "any", items=[])
        if kind == "any":
            own = self.own_enemy(expression)
            if own is not None:
                return own
        if kind in ("all", "any"):
            return dict(
                op=kind, items=[self.expression(x) for x in expression["items"]]
            )
        if kind == "not":
            return dict(op="not", item=self.expression(expression["item"]))
        if kind in ("runtime", "compare"):
            operand = expression if kind == "runtime" else expression["left"]
            right = (
                dict(kind="constant", value=True)
                if kind == "runtime"
                else expression["right"]
            )
            keys = {
                "selected_target_key_type": ("selected_target_key_type", None),
                "selected_hunter_stun_active": ("hunter_stunned", "玩家眩晕"),
                "self_basic_legendary_id": ("legendary_id", "怪物历战分类"),
                "self_current_stage_no": ("self_current_stage_no", "怪物所在地图编号"),
                "self_current_area_no": ("self_current_area_no", "怪物所在区域编号"),
            }
            key = operand.get("key")
            if operand.get("kind") == "runtime" and key in self.input_definitions:
                definition = dict(self.input_definitions[key])
                if definition.pop("boolean", False):
                    definition["options"] = [
                        dict(label="是", value=True),
                        dict(label="否", value=False),
                    ]
                elif (
                    key
                    in (
                        "unfair_ground_transform_distance_squared",
                        "unfair_point_combat_area_no",
                    )
                    and right.get("kind") == "constant"
                ):
                    definition["options"] = unfair_intervals(
                        field=definition,
                        threshold=right["value"],
                        separate_equal=key == "unfair_point_combat_area_no",
                    )
                self.inputs.setdefault(key, definition)
                if right.get("kind") == "constant":
                    return comparison(
                        key, expression.get("operator", "eq"), right["value"]
                    )
            if operand.get("kind") == "runtime" and key in SCENARIO_GUARDS:
                return comparison(key, "eq", True)
            if operand.get("kind") == "runtime" and key in SCENARIO_FACTS:
                return comparison(key, "eq", True)
            target_status = {k: label for k, _, label in ENEMY_TARGET_STATUS.values()}
            if operand.get("kind") == "runtime" and key in target_status:
                return self.boolean(key, "目标怪物处于" + target_status[key])
            if key in SCENARIO_VALUES and right.get("kind") == "constant":
                # AI state / interrupt fields the scenario fixes for combat.
                return comparison(key, expression.get("operator", "eq"), right["value"])
            if (
                kind == "compare"
                and right.get("kind") == "runtime"
                and all(
                    str(k).startswith(FIELD_KEY_PREFIXES)
                    for k in (key, right.get("key"))
                )
            ):
                # Two fields compared with each other (x64 field formulas):
                # one Boolean input per relation, as the game evaluates it.
                operator = expression.get("operator", "eq")
                offset = right.get("offset", 0)
                text = f"{right['key']}{offset:+d}" if offset else right["key"]
                label = (
                    f"{field_label(key)} {RELATION_SYMBOLS[operator]} {field_label(right['key'])}"
                    + (f" {offset:+d}" if offset else "")
                )
                return self.boolean(f"{RELATION_PREFIX}{key} {operator} {text}", label)
            if (
                str(key).startswith(FIELD_KEY_PREFIXES)
                and right.get("kind") == "constant"
            ):
                label = field_label(key)
                if kind == "runtime":
                    return self.boolean(key, label)
                names = self.extend_enums.get(key, {})
                # A small named enum lists every state, not only those tested.
                listed = (
                    [
                        dict(label=name, value=value)
                        for name, value in sorted(names.items(), key=lambda i: i[1])
                        if name != "MAX"
                    ]
                    if len(names) <= 16
                    else []
                )
                self.inputs.setdefault(key, dict(label=label, options=listed))
                value = right["value"]
                option = dict(
                    label=next((n for n, v in names.items() if v == value), str(value)),
                    value=value,
                )
                if option not in self.inputs[key]["options"]:
                    self.inputs[key]["options"].append(option)
                return comparison(key, expression.get("operator", "eq"), value)
            if (
                str(key).startswith("random_uint32_mod_")
                and right.get("kind") == "constant"
            ):
                return comparison(key, expression.get("operator", "eq"), right["value"])
            if (
                key == "self_unique_state_fixed_id"
                and right.get("kind") == "constant"
                and expression.get("operator", "eq") == "eq"
            ):
                # HasValue and equal: the effective posture is that unique state.
                return self.posture(2, right["value"])
            if key == "gimmick_reaction_type" and right.get("kind") == "constant":
                self.inputs.setdefault(
                    key,
                    dict(
                        label="正在反应的机关类型",
                        options=[dict(label="没有反应对象", value="NONE")],
                    ),
                )
                option = dict(label=right["value"], value=right["value"])
                if option not in self.inputs[key]["options"]:
                    self.inputs[key]["options"].append(option)
                return comparison(key, expression.get("operator", "eq"), right["value"])
            if str(key).startswith("unique_level:") and right.get("kind") == "constant":
                category = int(key.split(":", 1)[1])
                name = self.unique_levels.get(category) or str(category)
                self.inputs.setdefault(
                    key, dict(label=f"专用等级值 {name}", options=[])
                )
                option = dict(label=f"等级 {right['value']}", value=right["value"])
                if option not in self.inputs[key]["options"]:
                    self.inputs[key]["options"].append(option)
                return comparison(key, expression.get("operator", "eq"), right["value"])
            if (
                str(key).startswith("command_result:")
                and kind == "runtime"
                and self.table is not None
            ):
                argument = self.destinations.get(self.table)
                if argument is not None:
                    # One input per distinct cSetDest resource argument, like
                    # SCENE_INPUTS; the navigation query itself stays runtime.
                    identity = json.dumps(argument, ensure_ascii=False, sort_keys=True)
                    category = str(argument.get("_EditCategory", "")).split("] ")[-1]
                    return self.boolean(
                        "destination_found:"
                        + hashlib.sha1(identity.encode()).hexdigest()[:12],
                        f"能设置移动目的地（{category}）",
                    )
            if operand.get("kind") == "runtime" and str(key).startswith(
                ("selected_hunter_bad_condition:", "selected_hunter_status:")
            ):
                name = key.split(":", 1)[1]
                label = BAD_CONDITION_LABELS.get(name)
                return self.boolean(
                    key,
                    (
                        "玩家处于" + label
                        if label
                        else HUNTER_STATUS_LABELS.get(name, name)
                    ),
                )
            if key == "self_state_sign" and right.get("kind") == "constant":
                self.inputs.setdefault(key, dict(label="当前状态信号", options=[]))
                option = dict(
                    label=STATE_SIGN_LABELS.get(right["value"], right["value"]),
                    value=right["value"],
                )
                if option not in self.inputs[key]["options"]:
                    self.inputs[key]["options"].append(option)
                return comparison(key, expression.get("operator", "eq"), right["value"])
            if key == "environment_current_rank" and right.get("kind") == "constant":
                self.inputs.setdefault(
                    "quest_rank",
                    dict(
                        label="下位／上位",
                        hint="按当前任务或探索环境判定。活动任务为 1～3 星时是下位，4 星起是上位。",
                        options=[
                            dict(label=CURRENT_RANK_LABELS[value], value=value)
                            for value in (1, 2)
                        ],
                    ),
                )
                return comparison(
                    "quest_rank", expression.get("operator", "eq"), right["value"]
                )
            if (
                operand.get("kind") == "runtime"
                and key in keys
                and right.get("kind") == "constant"
            ):
                mapped, label = keys[key]
                if mapped == "hunter_stunned":
                    self.boolean(mapped, label)
                elif mapped == "selected_target_key_type":
                    # The scenario defaults the target to the player; the
                    # input lets other-monster and companion branches be read.
                    self.inputs.setdefault(
                        mapped,
                        dict(
                            label="当前目标类型",
                            hint="默认目标是玩家。选择其他目标类型可查看对应分支，选择“任意”则不限制目标类型。",
                            options=[
                                dict(label=name, value=value)
                                for value, name in TARGET_KEY_CATEGORIES.items()
                            ],
                        ),
                    )
                elif label:
                    self.inputs.setdefault(mapped, dict(label=label, options=[]))
                    option = dict(label=str(right["value"]), value=right["value"])
                    if option not in self.inputs[mapped]["options"]:
                        self.inputs[mapped]["options"].append(option)
                return comparison(
                    mapped, expression.get("operator", "eq"), right["value"]
                )
        return unknown("此处需要尚未提供或尚未核实的内部条件")

    def own_enemy(self, expression):
        """Fold cCheckSelfType ENEMY to "this model is that enemy ID".

        Native: getEnumValue(key) == -1, or Basic.EmID == getEnumValue(key).
        The key is spelled by the resource with a valid enemy ID name, so the
        lookup succeeds and the check is equality with this model's own ID.
        """
        items = expression["items"]
        if len(items) != 2 or any(item.get("kind") != "compare" for item in items):
            return None
        missing, same = items
        index = missing["left"].get("key", "")
        if not (
            index.startswith("enemy_enum_index:")
            and missing["right"] == dict(kind="constant", value=-1)
            and same["left"].get("key")
            in ("self_basic_enemy_id", "selected_enemy_basic_em_id")
            and same["right"].get("key") == index
            and missing.get("operator", "eq") == same.get("operator", "eq") == "eq"
        ):
            return None
        name = self.enemy_names.get(int(index.split(":", 1)[1]))
        if name is None:
            return None
        if same["left"]["key"] == "selected_enemy_basic_em_id":
            # CheckType.execute_Enemy on the selected target's context.
            self.inputs.setdefault(
                "selected_enemy_id", dict(label="当前目标怪物", options=[])
            )
            option = dict(label=self.enemy_display.get(name, name), value=name)
            if option not in self.inputs["selected_enemy_id"]["options"]:
                self.inputs["selected_enemy_id"]["options"].append(option)
            return comparison("selected_enemy_id", "eq", name)
        return comparison("self_enemy_id", "eq", name)

    def condition(self, node):
        command = str(
            node.get("commandType") or node.get("expectedCommandType") or ""
        ).rsplit(".", 1)[-1]
        scene = SCENE_INPUTS.get(command) or node.get("sceneInput")
        if scene and node.get("semanticEvidence") and node.get("summary"):
            # Reviewed checks over live scene/part state: the player sees one
            # input per distinct resource argument, labelled by the SDK summary.
            identity = json.dumps(
                node.get("argument", {}), ensure_ascii=False, sort_keys=True
            )
            key = scene + ":" + hashlib.sha1(identity.encode()).hexdigest()[:12]
            result = self.boolean(key, node["summary"])
            return result, self.describe(result)
        result = (
            self.expression(node["expression"])
            if "expression" in node
            else self.predicate(node["predicate"])
        )
        # Object/type guards can all be hidden from the ordinary condition text.
        # Keep the reviewed summary so their semantic source stays identifiable.
        text = self.describe(result) or node.get("summary", "")
        return result, text

    def describe(self, expression):
        op = expression["op"]
        if op == "table_history_interval":
            return f"按前次随机区间重定向后的余数 ≤ {expression['threshold']}"
        if op == "compare":
            key, value = expression["key"], expression["value"]
            if key == "ordinary_combat_snapshot":
                return "仍是本次普通战斗选招"
            if key == "quest_rank":
                operator = expression["operator"]
                if operator in ("eq", "ne") and value in (1, 2):
                    # The native getter always resolves to one of these ranks.
                    if operator == "ne":
                        value = 2 if value == 1 else 1
                    return CURRENT_RANK_LABELS[value]
                return (
                    f"下位／上位 {RELATION_SYMBOLS[operator]} "
                    f"{CURRENT_RANK_LABELS.get(value, value)}"
                )
            if key == "selected_target_key_type":
                name = TARGET_KEY_CATEGORIES.get(value, str(value))
                verb = "是" if expression["operator"] == "eq" else "不是"
                return f"当前目标{verb}{name}"
            if key in SCENARIO_GUARDS:
                return SCENARIO_GUARDS[key]
            if (
                str(key).startswith((*FIELD_KEY_PREFIXES, RELATION_PREFIX))
                and key in self.inputs
            ):
                option = next(
                    (
                        o["label"]
                        for o in self.inputs[key].get("options", [])
                        if o["value"] == value
                    ),
                    str(value),
                )
                if type(value) is bool:
                    return self.inputs[key]["label"] + (
                        "成立"
                        if value == (expression["operator"] == "eq")
                        else "不成立"
                    )
                symbol = {
                    "lt": "<",
                    "le": "≤",
                    "gt": ">",
                    "ge": "≥",
                    "eq": "=",
                    "ne": "≠",
                }[expression["operator"]]
                return f"{self.inputs[key]['label']} {symbol} {option}"
            if key in SCENARIO_FACTS:
                return SCENARIO_FACTS[key]
            if key in ("ai_state_current", "ai_state_pending"):
                return (
                    "当前" if key == "ai_state_current" else "待切换"
                ) + f" AI 状态为 {value}"
            if str(key).startswith("random_uint32_mod_"):
                modulus = int(key.split(":", 1)[0].rsplit("_", 1)[-1])
                return f"随机整数 % {modulus} ≤ {value}"
            if key == "self_state_sign":
                text = STATE_SIGN_LABELS.get(value, value)
                return (
                    "状态信号：" if expression["operator"] == "eq" else "状态信号不是："
                ) + text
            field = self.inputs.get(key) or AI_INTERRUPT_FIELDS.get(key, {})
            label = field.get("label", "条件")
            if key == "distance_horizontal":
                label = "玩家与怪物的水平距离"
            operator = {
                "lt": "<",
                "le": "≤",
                "gt": ">",
                "ge": "≥",
                "eq": "=",
                "ne": "≠",
            }[expression["operator"]]
            if type(value) is bool:
                positive = value if expression["operator"] == "eq" else not value
                return label + ("成立" if positive else "不成立")
            if key == "battle_phase" and expression["operator"] == "eq":
                return f"当前为阶段 {value + 1}" if 0 <= value <= 4 else "指定战斗阶段"
            if key == "self_enemy_id":
                return (
                    "本怪物是 " if expression["operator"] == "eq" else "本怪物不是 "
                ) + self.enemy_display.get(value, value)
            option = next(
                (
                    o["label"]
                    for o in field.get("options", [])
                    if o.get("value") == value
                ),
                None,
            )
            if option is not None and expression["operator"] in ("eq", "ne"):
                # A space only before internal (ASCII) names: "不是飞行", "不是 NONE".
                negated = "不是" + (" " if str(option)[:1].isascii() else "")
                return f"{label}{'：' if expression['operator'] == 'eq' else negated}{option}"
            return (
                f"{label} {operator} {value:g}"
                if isinstance(value, (int, float))
                else f"{label} {operator} {value}"
            )
        if op in ("all", "any") and not expression["items"]:
            return (
                "按此处的资源参数，条件恒成立"
                if op == "all"
                else "按此处的资源参数，条件恒不成立"
            )
        if op in ("all", "any"):
            items = [
                self.describe(x)
                for x in expression["items"]
                if x.get("key") not in HIDDEN_GUARDS
            ]
            items = list(dict.fromkeys(items))
            if len(items) == 1:
                return items[0]
            return ("，并且" if op == "all" else "，或者").join(items)
        if op == "not":
            return "不满足：" + self.describe(expression["item"])
        return expression["reason"]

    def presentation(self, condition):
        """Labels describe both outcomes; ordinary-selection guards stay explicit."""
        if condition["op"] == "table_history_interval":
            return dict(
                category="random",
                title="依据前次记录处理本次随机值",
                trueLabel=f"重定向后的随机余数 ≤ {condition['threshold']}",
                falseLabel=f"重定向后的随机余数 > {condition['threshold']}",
                snapshotGuard=False,
                compact=False,
            )
        parts = (
            condition.get("items", [condition])
            if condition["op"] == "all"
            else [condition]
        )
        shown = [p for p in parts if p.get("key") not in HIDDEN_GUARDS]
        comparisons = [p for p in shown if p["op"] == "compare"]
        keys = {p["key"] for p in comparisons}
        random_keys = [k for k in keys if str(k).startswith("random_uint32_mod_")]
        if random_keys and len(comparisons) == 1 and comparisons[0]["operator"] == "le":
            test = comparisons[0]
            if self.table is not None and self.table[0] in self.history_tables:
                return dict(
                    category="random",
                    title="依据本次随机值继续",
                    trueLabel=f"原始随机余数 ≤ {test['value']}",
                    falseLabel=f"原始随机余数 > {test['value']}",
                    snapshotGuard=False,
                    compact=False,
                )
            modulus = int(test["key"].split(":", 1)[0].rsplit("_", 1)[-1])
            hit = min(max(int(test["value"]) + 1, 0), modulus)
            return dict(
                category="random",
                title="随机分支",
                trueLabel=f"随机命中（按均匀分布约 {hit * 100 // modulus}%）",
                falseLabel=f"未命中（约 {100 - hit * 100 // modulus}%）",
                snapshotGuard=False,
                compact=False,
            )
        category = (
            "distance"
            if keys & set(DISTANCE_KEYS)
            else (
                "angle"
                if any(k.startswith("angle_") for k in keys)
                else (
                    "phase"
                    if "battle_phase" in keys
                    else "state" if keys - {"selected_target_key_type"} else "internal"
                )
            )
        )
        if len(shown) == 1 and len(comparisons) == 1:
            test = comparisons[0]
            reverse = {
                "lt": "ge",
                "le": "gt",
                "gt": "le",
                "ge": "lt",
                "eq": "ne",
                "ne": "eq",
            }
            negative = dict(test, operator=reverse[test["operator"]])
            title = self.inputs.get(test["key"], {}).get("label", "目标检查")
            if test["key"] == "distance_horizontal":
                title = "玩家与怪物的水平距离"
            true_label, false_label = self.describe(test), self.describe(negative)
            if test["key"] == "battle_phase":
                false_label = "其他阶段"
        else:
            title = (
                self.describe(condition) if category != "internal" else "额外状态条件"
            )
            true_label, false_label = "满足上述条件", "不满足上述条件"
        return dict(
            category=category,
            title=title,
            trueLabel=true_label,
            falseLabel=false_label,
            snapshotGuard=any(
                p.get("key") == "ordinary_combat_snapshot" for p in parts
            ),
            compact=category == "internal",
        )

    def node(self, table, node):
        kind = node["kind"]
        result = dict(kind=kind, sourceRef=ref(table, node["id"]))
        for role in ("true", "false", "next", "resume", "fallback"):
            if role in node:
                result[role] = ref(table, node[role])
        if kind == "condition":
            self.table = (table, node["id"])
            result["condition"], result["title"] = self.condition(node)
            self.table = None
            result["presentation"] = self.presentation(result["condition"])
            result["executionGuard"] = node.get("summary", "").startswith(
                ("有效命令工作", "当前 actor")
            )
            if (
                (node.get("commandType") or node.get("expectedCommandType"))
                == UNFAIR_ROUTINE_COMMAND
                and node.get("queryContract")
                and node.get("semanticEvidence")
                and result["condition"]["op"] == "all"
            ):
                result["title"] = "目标猎人是否需要特殊应对"
                result["presentation"].update(
                    title=result["title"],
                    category="state",
                    compact=False,
                    trueLabel="需要特殊应对",
                    falseLabel="无需特殊应对",
                )
                result["checks"] = (
                    "目标猎人做出特定的绳索悬挂或摆荡动作、首次导航查询未找到匹配点、"
                    "脚下有动物专用地形或兽道标记，或在特定地图上与怪物被指定战斗区边界隔开时，都可能触发特殊应对。"
                    "只有判定成立时才开启特殊应对状态，后续行动由怪物自己的行为表决定。"
                    "计时到期时，怪物会请求返回区域中心，"
                    "切换成功后才进入返回流程。退出战斗可重置状态。（cCheckUnfairRoutineActive）"
                )
            elif result["presentation"]["compact"]:
                # What this internal check reads, for the node and its panel.
                result["checks"] = checked_subject(node)
        elif kind == "action":
            action = node["action"]
            name = action.get("displayName", "")
            if name == action["actionClass"]:
                name = CLASS_EXPLANATIONS.get(name)
            technical = self.technical_names[action_key(action)]
            result["title"] = name or technical
            result["technicalName"] = technical
            result["nameStatus"] = "explanatory" if name else "unresolved"
            result["identity"] = [
                action["source"],
                action["actionGuid"],
                action["parameterVariantGuid"],
            ]
            result["note"] = "动作请求；执行结果仍受游戏状态影响。"
        elif kind == "call":
            target = next(
                t for t in self.graph["tables"] if t["tableGuid"] == node["targetTable"]
            )
            result.update(
                title="继续判断", target=ref(target["tableGuid"], target["entry"])
            )
            if "resultKey" in node:
                result["resultKey"] = node["resultKey"]
        elif kind == "weighted_random":
            result.update(
                title="从仍可用的候选中选择",
                candidates=[
                    dict(
                        id=c["id"],
                        target=ref(table, candidate_node_id(c)),
                        weight=c["weight"],
                        filteringUnknown=bool(
                            c.get(
                                "skipTableReferences",
                                node.get("skipTableReferences", []),
                            )
                        ),
                    )
                    for c in node["candidates"]
                ],
                note="这里只展示当前选择的权重。候选排除和随机结果未知时保留全部可能分支。",
            )
        elif kind == "return":
            result.update(title="结束本段判断，返回此前流程", value=node.get("value"))
        elif kind == "mutation":
            effect = node["effect"]
            titles = {
                "set_destination": "调整移动目标",
                "set_timer_state": "更新出招计时",
                "set_float_value": "更新行为记录",
                "request_btable": "等待切换战斗流程",
                "yield_without_action_request": "本次动作请求被暂缓",
                "request_actor_helper_skipped_then_yield": "等待动作调度",
            }
            result.update(title=titles.get(effect, "更新战斗状态"), effect=effect)
            if node.get("summary") and effect in {
                "set_float_value",
                "set_bool_value",
                "set_timer_state",
                "request_dynamic_action",
                "read_action_dispatch",
                "apply_native_field_writes",
                "apply_boolean_command_effects",
                "update_target_positions",
                "request_exclusive_point",
                "write_native_direction",
                "request_desire_recovery",
                "apply_desire_recovery_tail_writes",
                "write_table_history",
                "skip_dynamic_action_request",
            }:
                result["title"] = node["summary"]
            if node.get("variableUpdate"):
                result["variableUpdate"] = dict(node["variableUpdate"])
                if node.get("commandGuard"):
                    result["updateGuard"] = self.expression(node["commandGuard"])
            if node.get("stateUpdates"):
                result["stateUpdates"] = dict(node["stateUpdates"])
            if node.get("targetUpdates"):
                result["targetUpdates"] = deepcopy(node["targetUpdates"])
            for field in (
                "requestSource",
                "convertedActionId",
                "commandEffectsComplete",
            ):
                if field in node:
                    result[field] = deepcopy(node[field])
            if node.get("dynamicAction"):
                result["dynamicAction"] = True
                result["note"] = node["implementationBoundary"]
            elif node.get("implementationBoundary"):
                result["note"] = node["implementationBoundary"]
            if effect == "apply_native_field_writes":
                result["fieldUpdates"] = [
                    dict(
                        key="extend:"
                        + write["destination"]["contextType"]
                        + "."
                        + write["destination"]["field"],
                        sourceKey="extend:"
                        + write["value"]["contextType"]
                        + "."
                        + write["value"]["field"],
                    )
                    for write in node["partialImplementationEffects"]
                    if write["value"]["kind"] == "self_extend_field"
                ]
            result["invalidateSnapshot"] = effect not in (
                "set_destination",
                "set_timer_state",
                "set_float_value",
                "set_bool_value",
                "read_action_dispatch",
                "write_table_history",
                "apply_boolean_command_effects",
                "apply_desire_recovery_tail_writes",
                "skip_dynamic_action_request",
            )
            if (
                effect == "write_context_field"
                and node.get("nativeField") == UNFAIR_ACTIVE_FIELD
            ):
                result["title"] = node["summary"]
                result["invalidateSnapshot"] = False
            if node.get("dispatchTarget"):
                target = next(
                    t
                    for t in self.graph["tables"]
                    if t["tableGuid"] == node["dispatchTarget"]
                )
                result["dispatch"] = ref(target["tableGuid"], target["entry"])
        else:
            result.update(
                title="此处仍有未核实的战斗逻辑",
                note="接入关系、判断或副作用需要继续核查。",
                invalidateSnapshot=True,
            )
            if node.get("boundaryKind") == "partial_request_effects":
                result.update(
                    title="恢复动作请求的部分副作用待核实", note=node["reason"]
                )
                result["continuationKind"] = node["continuationKind"]
                for field in (
                    "requestSource",
                    "convertedActionId",
                    "commandEffectsComplete",
                ):
                    result[field] = deepcopy(node[field])
            if node.get("boundaryKind") == "native_call_effects":
                result.update(
                    note=node["reason"],
                    boundaryKind="native_call_effects",
                    continuationKind=node["continuationKind"],
                )
            if "resume" in node and node.get("parameterBindingBoundary"):
                result.update(
                    title="动作身份待核查",
                    note="动作请求与保存的继续位置已恢复，具体动作参数尚未对应。",
                )
            if "resume" in node and node.get("parameterBindingBoundary"):
                result.update(
                    title="动作身份待核查",
                    note="动作请求与保存的继续位置已恢复，具体动作参数尚未对应。",
                )
        return result


def checked_subject(node):
    """A short name of what a condition node checks, from its own source."""
    command = str(node.get("commandType") or node.get("expectedCommandType") or "")
    name = command.rsplit(".", 1)[-1]
    summary = node.get("summary") or ""
    if summary and summary != name:
        return summary if not name else f"{summary}（{name}）"
    return name or "未命名的内部判断"


def successors(node):
    result = [
        node[k]
        for k in ("true", "false", "next", "resume", "fallback", "target", "dispatch")
        if k in node
    ]
    return result + [c["target"] for c in node.get("candidates", [])]


def reachable(nodes, start):
    seen, pending = set(), [start]
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        pending.extend(successors(nodes[key]))
    return seen


def build_player_view(graph):
    compiler = PlayerCompiler(graph)
    nodes = {
        ref(t["tableGuid"], n["id"]): compiler.node(t["tableGuid"], n)
        for t in graph["tables"]
        for n in t["nodes"]
    }
    tables = {t["tableGuid"]: t for t in graph["tables"]}
    local = graph.get("localBattleEntry", graph["entry"])
    main = ref(local, tables[local]["entry"])
    entries = [
        dict(
            id=main,
            label="普通战斗选招",
            relation="local_verified",
            slot="COMBAT",
            group=SLOT_GROUPS[0][0],
            note="从本怪物已恢复的 Combat 选招入口开始；进入战斗的全部过程仍有未知部分。",
        )
    ]
    # Each further slot is queued by the listed AI states or interrupts; the
    # trigger conditions of those owners stay outside the local BTable.
    order = [slot for _, slots in SLOT_GROUPS for slot in slots]
    for slot in sorted(
        graph.get("schedulerSlots", []),
        key=lambda s: order.index(s["slot"]) if s["slot"] in order else len(order),
    ):
        target = slot.get("dispatchTarget")
        if slot["slot"] == "COMBAT" or target not in tables:
            continue
        owners = sorted({r["owner"].rsplit(".", 1)[-1] for r in slot["requestedBy"]})
        entries.append(
            dict(
                id=ref(target, tables[target]["entry"]),
                label=slot["label"],
                relation="scheduler_slot",
                slot=slot["slot"],
                group=slot["group"],
                requestedBy=owners,
                note=(
                    "由 "
                    + "、".join(owners)
                    + " 请求切换到此行为表；触发这些状态的条件不在本表内。"
                    if owners
                    else "未找到请求此槽的 AI 状态或中断。"
                ),
            )
        )
    covered = set()
    for entry in entries:
        covered.update(reachable(nodes, entry["id"]))
    connected = reachable(nodes, main)
    # A native dispatcher entry proves a local entry, not its upstream scheduling.
    for source, entry in graph.get("resourceEntries", {}).items():
        if "_CommonAttack." not in source or entry.get("tableGuid") not in tables:
            continue
        t = tables[entry["tableGuid"]]
        key = ref(t["tableGuid"], t["entry"])
        if key not in covered:
            entries.append(
                dict(
                    id=key,
                    label="普通攻击局部入口（接入位置待核查）",
                    relation="unknown",
                    group=UNATTACHED_GROUP,
                    note="该局部入口来自本资源调度器。不能据此断言普通战斗会在当前条件下进入这里。",
                )
            )
            covered.update(reachable(nodes, key))
    incoming = {target for n in nodes.values() for target in successors(n)}
    # Keep the original combat branches first. A recovered table method gives
    # us a local starting point, but does not establish an upstream request.
    candidates = []
    for t in graph["tables"]:
        key = ref(
            table=t["tableGuid"],
            node=t["entry"],
        )
        combat = any(
            part in t.get("resource", "") for part in ("_Combat.", "_CommonAttack.")
        )
        if not combat and (
            key not in nodes
            or not t.get("nativeMethod")
            or t.get("evidence", {}).get("method") != t["nativeMethod"]
        ):
            continue
        candidates.append((not combat, key in incoming, t["tableGuid"], key))
    for other, _, _, key in sorted(candidates):
        if key in covered:
            continue
        branch = reachable(
            nodes=nodes,
            start=key,
        )
        visible = branch - covered if other else branch
        names = list(
            dict.fromkeys(
                nodes[n]["title"]
                for n in sorted(visible)
                if nodes[n]["kind"] == "action"
            )
        )
        if not names:
            continue
        entries.append(
            dict(
                id=key,
                label="局部分支：" + "、".join(names[:2]) + "（接入待核查）",
                relation="unknown",
                group=UNATTACHED_GROUP,
                note="保留已恢复的本地条件与动作；上游入口尚未接通。",
            )
        )
        covered.update(branch)
    for key, thresholds in compiler.thresholds.items():
        field = compiler.inputs.setdefault(key, dict(label="水平距离"))
        if field.get("signed"):
            field.update(
                signed_intervals(thresholds, unit=field.get("unit", "游戏距离值"))
            )
            field["numericRange"] = dict(min=SIGNED_FLOOR, max=None)
            continue
        field.update(
            distance_intervals(
                thresholds,
                maximum=180 if field.get("angle") else None,
                unit="度" if field.get("angle") else field.get("unit", "游戏距离值"),
            )
        )
        field["numericRange"] = dict(min=0, max=180 if field.get("angle") else None)
    input_hints(compiler.inputs)
    return dict(
        schemaVersion=1,
        scenario=dict(
            label="单人或作为主机的玩家是怪物的当前目标；怪物处于战斗 AI 状态，没有待切换状态，也没有待处理或已存在的诱导、骑乘、登场、退场中断；行为表动作请求未被屏蔽",
            inputs=dict(
                selected_target_key_type=0,
                ordinary_combat_snapshot=True,
                self_enemy_id=graph["enemyId"],
                **{key: True for key in SCENARIO_GUARDS},
                **SCENARIO_VALUES,
            ),
            # Standing assumptions kept after an action; the other inputs
            # describe one selection snapshot and are cleared by the engine.
            persistent=sorted({"self_enemy_id", *SCENARIO_GUARDS, *SCENARIO_FACTS}),
        ),
        inputs=compiler.inputs,
        persistentState=sorted(
            key
            for key in compiler.inputs
            if key.startswith(("table_param:", "table_history:"))
        ),
        entries=entries,
        nodes=nodes,
        coverage=dict(
            connectedNodes=len(connected),
            connectedActions=sum(nodes[k]["kind"] == "action" for k in connected),
            slotEntries=sum(e["relation"] == "scheduler_slot" for e in entries),
            unattachedEntries=sum(e["relation"] == "unknown" for e in entries),
        ),
        limits=[
            "初始条件只筛选第一次选招。动作执行或等待后，后续条件需要重新判断。",
            "距离采用游戏判断值，尚未确认与米的换算。",
            "接入位置未恢复的局部流程不计入已知入口的下一招。",
        ],
    )


def enrich_models(models, output):
    """Add player semantics to already extracted JSON; native provenance is unchanged."""
    models, output = Path(models), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    paths = sorted(models.glob("em*.v*.json"))
    if not paths:
        raise ValueError("没有已提取的怪物图 JSON")
    for path in track(paths, "生成玩家视图"):
        graph = json.loads(path.read_text(encoding="utf8"))
        if graph.get("storage"):
            raise ValueError(
                "玩家视图需要 .tmp 中的完整研究模型，不能读取已发布的精简模型"
            )
        if graph.get("artifactKind") != "extracted_battle_graph":
            raise ValueError("玩家视图只接受已提取的语义图")
        registry = RuleRegistry.load()
        for prepare in hooks("prepare_player_graph"):
            prepare(graph, registry)
        graph["rules"] = registry.data
        graph["coverage"]["unknownConditions"] = sum(
            (
                expression_unknown(n["expression"])
                if "expression" in n
                else n["predicate"].get("status") != "verified"
            )
            for t in graph["tables"]
            for n in t["nodes"]
            if n["kind"] == "condition"
        )
        refresh_action_names(graph)
        graph["playerView"] = build_player_view(graph)
        (output / path.name).write_text(
            json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
        print("PLAYER", graph["enemyId"], graph["playerView"]["coverage"], flush=True)


def refresh_action_names(graph):
    """Use the existing descriptive-name policy, keeping exact identity bindings."""
    bindings = {}
    for table in graph["tables"]:
        for node in table["nodes"]:
            if node["kind"] != "action":
                continue
            action = node["action"]
            binding = action.get("nameBinding")
            if not binding:
                continue
            name = CLASS_EXPLANATIONS.get(action["actionClass"])
            if name and binding.get("origin") == "technical_class_name":
                action["displayName"] = name
                binding.update(displayName=name, origin="action_class_explanation")
            identity = (
                action["source"],
                action["actionGuid"],
                action["parameterVariantGuid"],
            )
            bindings[identity] = binding
    if graph.get("actionNameCatalog") is not None:
        graph["actionNameCatalog"]["bindings"] = list(bindings.values())
