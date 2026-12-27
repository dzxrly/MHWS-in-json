"""Reviewed common-command cases, bound to resource values and native fields.

Only the listed cases are accepted. Runtime keys describe raw fields or the
explicit target/parts queries, rather than assuming a command's final result.
"""

import json
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
from ..config import (
    BAD_CONDITION_LABELS,
    CURRENT_RANK_LABELS,
    ENEMY_TARGET_STATUS,
    ENEMY_TARGET_STATUS_FALSE,
    EVIDENCE_DIR,
    EVIDENCE_KEYS,
    HUNTER_BAD_CONDITION_INDEX,
    HUNTER_BAD_CONDITION_SOURCE,
    HUNTER_STATUS_BITS,
    HUNTER_STATUS_LABELS,
    HUNTER_STATUS_SOURCE,
    STATE_SIGN_LABELS,
    STATE_SIGN_SOURCE,
    COMMON_COMMAND_PREFIX,
    CONDITION_FIELDS as FIELDS,
)
from ..native.symbols import Method, direct_callees, find_method, method_stem
from ..resources.reader import typed
from .expressions import runtime, compare, combined
from .values import enum_number, scalar
from .navigation_conditions import _verify_chain, recover_navigation_condition


@lru_cache(maxsize=1)
def receipt():
    return json.loads(
        Path(EVIDENCE_DIR / "condition_evidence.v1.json").read_text(encoding="utf-8")
    )


def verify_break_parts(pe, metadata):
    """Verify both branches of the part check and its GUID lookup chain."""
    document = receipt()
    methods = {}
    for row in document["evidence"]["break_parts"]:
        stem = method_stem(name=row["method"])
        name, address = find_method(
            metadata=metadata,
            spec=Method(
                type=row["type"],
                name=stem,
                params=tuple(row["signature"]["params"]),
            ),
        )
        if name != row["method"] or address != int(row["address"], base=16):
            raise ValueError(f"部位破坏条件的方法身份变化：{row['type']}.{stem}")
        methods[stem] = address
    _verify_chain(
        pe=pe,
        metadata=metadata,
        document=document,
        key="break_parts",
        prefix="breakParts",
    )
    if not {methods["getBreakPartsIndex"], methods["get_IsBreakAll"]} <= direct_callees(
        pe=pe,
        start=methods["onExecute"],
    ) or methods["getPartsBreakIndex"] not in direct_callees(
        pe=pe,
        start=methods["getBreakPartsIndex"],
    ):
        raise ValueError("部位破坏条件的索引查询或完整破坏判定调用变化")


@lru_cache(maxsize=1)
def recovered_receipt():
    return json.loads(
        (EVIDENCE_DIR / "recovered_conditions.v1.json").read_text(encoding="utf-8")
    )


def enum_name(value):
    return str(scalar(value)).split("] ", 1)[-1]


def _enemy_label(resources, value):
    """Official monster name for an Enemy enum value, else its enum name."""
    name = enum_name(value)
    if resources is not None:
        try:
            return resources.enemy_name(name)["displayName"]
        except ValueError:
            pass
    return name


def _player_target_status(argument):
    """Return the player branch of CheckStatus for a reviewed case, or None."""
    category = enum_number(argument["_EditCategory"])
    if category == 2:
        name = enum_name(typed(argument["BadConditions"])[1]["_EditArg"])
        if name == "STUN" or name not in HUNTER_BAD_CONDITION_INDEX:
            return None
        index = HUNTER_BAD_CONDITION_INDEX[name]
        player = runtime(
            "selected_hunter_bad_condition:" + name,
            HUNTER_BAD_CONDITION_SOURCE.format(index=index),
        )
        return player, False, "当前目标处于" + BAD_CONDITION_LABELS.get(name, name)
    if category == 3:
        name = enum_name(typed(argument["Status"])[1]["_EditArg"])
        if name not in HUNTER_STATUS_BITS:
            return None
        player = runtime(
            "selected_hunter_status:" + name,
            HUNTER_STATUS_SOURCE.format(
                bits="/".join(map(str, HUNTER_STATUS_BITS[name]))
            ),
        )
        return (
            player,
            False,
            HUNTER_STATUS_LABELS[name].replace("玩家", "当前目标（玩家）"),
        )
    return None


def _enemy_target_status(argument):
    """Reviewed monster-target status, unconditional "false", or unknown."""

    category = enum_number(value=argument["_EditCategory"])
    if category == 2:
        name = enum_name(value=typed(value=argument["BadConditions"])[1]["_EditArg"])
        if name in ("FROZEN", "SPIDER_WEB"):
            return "false"
        # execute_BadCondition passes the monster condition ID to isActive.
        first = {"PARALYSE": 5, "SLEEP": 7}.get(name)
        if first is None:
            return None
        states = combined(
            "any",
            *(
                compare(
                    key=f"selected_enemy_condition_state:{index}",
                    value=1,
                    source=f"目标怪物 cEmModuleConditions.isActive({first}) 检查 _Conditions[{index}]._State",
                )
                for index in (first, first + 1)
            ),
        )
        return states, BAD_CONDITION_LABELS[name]
    if category != 3:
        return None
    name = enum_name(typed(argument["Status"])[1]["_EditArg"])
    if name in ENEMY_TARGET_STATUS_FALSE:
        return "false"
    if name not in ENEMY_TARGET_STATUS:
        return None
    key, source, label = ENEMY_TARGET_STATUS[name]
    return runtime(key, source), label


def _part_name(resources, enemy_id, guid):
    """The official name (or _PartsType name) of one EmParamParts part."""
    owner = "Em" + enemy_id[2:9]
    path = f"STM/GameDesign/Enemy/{owner[:6]}/{owner[7:]}/Data/{owner}_Param_Parts.user.3.json"
    try:
        body = resources.read(path)
    except FileNotFoundError:
        return None
    matches = [
        typed(item)[1]
        for item in typed(body["_PartsArray"])[1]["_DataArray"]
        if typed(item)[1]["_InstanceGuid"] == guid
    ]
    return resources.part_name(matches[0]["_PartsType"]) if len(matches) == 1 else None


def recover_condition(node, enemy_id, resources):
    command = node.get("commandType", "")
    if not command.startswith(COMMON_COMMAND_PREFIX):
        # Monster-specific commands are reviewed in their own monster modules.
        from .monster_rules import hooks

        for recover in hooks("recover_condition"):
            recovered = recover(node, enemy_id, resources)
            if recovered is not None:
                return recovered
        return None
    navigation = recover_navigation_condition(
        node=node,
        resources=resources,
    )
    if navigation is not None:
        return navigation
    argument = node["argument"]
    guard = runtime(
        "enemy_command_work_valid",
        FIELDS["command_work_valid"],
    )
    self_valid = runtime(
        "self_target_context_valid",
        FIELDS["target_context"],
    )
    selected = FIELDS["selected_target"]
    key = command.rsplit(".", 1)[-1]
    extra = {}
    if key == "cCheckDepletionReadyEnd":
        # The current exact Depletion type inherits isReadyEnd() == true;
        # this is its readiness flag, not its active/fatigue state.
        evidence = recovered_receipt()["evidence"]["depletion_ready_end"]
        flag = "context:Conditions.Depletion._IsReadyEndFrag"
        return dict(
            expression=combined(
                "all", guard, runtime(flag, "Depletion 的结束就绪标志")
            ),
            summary="能量枯竭的结束就绪标志已设置",
            semanticStatus="reviewed_native_semantics",
            semanticEvidence=deepcopy(evidence),
            inputDefinitions={flag: dict(label="能量枯竭结束就绪", boolean=True)},
        )
    elif key == "cCheckSelfType":
        category = enum_number(argument["_EditCategory"])
        evidence = "self_type"
        if category == 2:
            value = scalar(typed(argument["QuestRank"])[1]["_EditArg"])
            if type(value) is not int or value not in CURRENT_RANK_LABELS:
                return None
            expression = compare(
                "environment_current_rank",
                value,
                source="EnvironmentManager.get_CurrentRank 的实际返回值；资源等级经 getTYPEFromFixed 校验",
            )
            summary = f"当前为{CURRENT_RANK_LABELS[value]}"
        elif category == 5:
            # Basic.RoleID (+0x4c) == the resource RoleID.
            raw = typed(argument["RoleID"])[1]["_EditArg"]
            name, value = enum_name(raw), enum_number(raw)
            expression = compare(
                "context:Basic.RoleID", value, source=FIELDS["role_id"]
            )
            summary = "自身 RoleID 为 " + name
            extra["inputEnums"] = {"context:Basic.RoleID": {name: value}}
        elif category == 6:
            value = enum_number(typed(argument["LegendaryID"])[1]["_EditArg"])
            expression = compare(
                "self_basic_legendary_id",
                value,
                source=FIELDS["legendary_id"],
            )
            summary = "自身历战分类为 " + str(
                scalar(typed(argument["LegendaryID"])[1]["_EditArg"])
            )
        elif category == 7:
            value = enum_number(typed(argument["RewardRank"])[1]["_EditArg"])
            if type(value) is not int or not 0 <= value <= 10:
                return None
            # The input is the native conversion's output: missing or invalid
            # serialized rank becomes 1, rather than a quest/legendary rank.
            rank = "self_effective_reward_rank"
            expression = compare(
                rank,
                value,
                source="get_DifficultyRate()._RewardRank 经 getEM_REWARD_RANKFromFixed 转换；缺失或失败时为 1",
            )
            summary = f"怪物当前报酬等级为 {value}"
            extra["inputDefinitions"] = {
                rank: dict(
                    label="怪物当前报酬等级（原生转换后）", number=True, min=0, max=10
                )
            }
            extra["semanticEvidence"] = deepcopy(
                recovered_receipt()["evidence"]["self_reward_rank"]
            )
        elif category == 1:
            value = enum_number(typed(argument["Enemy"])[1]["_EditArg"])
            mapped = runtime(
                f"enemy_enum_index:{value}",
                "EnumMaker.getEnumValue：在当前 Enemy 枚举表查找资源枚举 key，未找到返回 -1",
            )
            expression = combined(
                "any",
                dict(
                    kind="compare",
                    operator="eq",
                    left=mapped,
                    right=dict(kind="constant", value=-1),
                ),
                dict(
                    kind="compare",
                    operator="eq",
                    left=runtime("self_basic_enemy_id", FIELDS["enemy_id"]),
                    right=mapped,
                ),
            )
            summary = "自身怪物类型匹配 " + _enemy_label(
                resources, typed(argument["Enemy"])[1]["_EditArg"]
            )
            extra["detail"] = (
                "资源枚举先映射为 Enemy ID；映射为 -1 时此原生判断返回真。不能仅凭本页怪物 ID 把分支裁掉。"
            )
        else:
            return None
        expression = combined("all", guard, self_valid, expression)
    elif key == "cCheckTargetType" and enum_number(argument["_EditCategory"]) == 2:
        evidence = "target_type"
        expression = combined(
            "all", guard, compare("selected_target_key_type", 0, source=selected)
        )
        summary = "当前有效目标是玩家"
    elif key == "cCheckTargetType" and enum_number(argument["_EditCategory"]) == 3:
        evidence = "target_type"
        expression = combined(
            "all", guard, compare("selected_target_key_type", 2, source=selected)
        )
        summary = "当前有效目标是随从"
    elif key == "cCheckTargetType" and enum_number(argument["_EditCategory"]) == 5:
        # EVENT: cEnemyContext.Event (+0x200) .RequestEventPlayArg (+0x18)
        # ._PlayTargetType (+0x38) == the resource Event value.
        evidence = "target_type"
        raw = typed(argument["Event"])[1]["_EditArg"]
        name, value = enum_name(raw), enum_number(raw)
        field = "context:Event.RequestEventPlayArg._PlayTargetType"
        expression = combined("all", guard, compare(field, value, source=field[8:]))
        summary = "事件目标类型 PlayTargetType 为 " + name
        extra["inputEnums"] = {field: {name: value}}
    elif key == "cCheckTargetType" and enum_number(argument["_EditCategory"]) == 1:
        evidence = "target_type_enemy"
        name = _enemy_label(resources, typed(argument["Enemy"])[1]["_EditArg"])
        # getEnemyManageInfo(key) -> holder whose context has
        # _FlagArray[DONE_CONTEXT_SETUP_END]; CheckType.execute_Enemy is false
        # for no holder, true when getEnumValue(key) == -1, otherwise compares
        # the target's Basic.EmID with the mapped value.
        value = enum_number(typed(argument["Enemy"])[1]["_EditArg"])
        mapped = runtime(
            f"enemy_enum_index:{value}",
            "EnumMaker.getEnumValue：在当前 Enemy 枚举表查找资源枚举 key，未找到返回 -1",
        )
        expression = combined(
            "all",
            guard,
            compare("selected_target_key_type", 1, source=selected),
            runtime("selected_enemy_context_ready", FIELDS["selected_enemy_ready"]),
            combined(
                "any",
                dict(
                    kind="compare",
                    operator="eq",
                    left=mapped,
                    right=dict(kind="constant", value=-1),
                ),
                dict(
                    kind="compare",
                    operator="eq",
                    left=runtime(
                        "selected_enemy_basic_em_id", FIELDS["selected_enemy_id"]
                    ),
                    right=mapped,
                ),
            ),
        )
        summary = "当前有效目标是怪物 " + name
        extra["detail"] = "目标键必须是怪物；目标为玩家时此判断为假。"
    elif key == "cCheckTargetStatus" and (
        _player_target_status(argument)
        or _enemy_target_status(argument) not in (None, "false")
    ):
        evidence = "target_status"
        branches = []
        found = _player_target_status(argument)
        if found:
            player, enemy_known, summary = found
            branches.append(
                combined(
                    "all",
                    compare("selected_target_key_type", 0, source=selected),
                    runtime(
                        "selected_hunter_context_valid",
                        "由选中键查询玩家 Context 且其角色模块存在",
                    ),
                    player,
                )
            )
        enemy = _enemy_target_status(argument)
        if enemy == "false":
            extra["detail"] = "目标为玩家时读取玩家状态，目标为怪物时返回假。"
        else:
            if enemy is None:
                enemy = dict(
                    kind="unknown", reason="目标为怪物时的状态映射尚未逐项固化"
                )
                extra["detail"] = (
                    "目标为玩家时读取玩家状态，目标为怪物时的分支保留未知。"
                )
            else:
                enemy, label = enemy
                if enum_number(value=argument["_EditCategory"]) == 2:
                    chains = receipt()["evidence"]
                    is_active = next(
                        row
                        for row in chains["target_stun"]
                        if row["type"] == "app.cEmModuleConditions"
                    )
                    extra["semanticEvidence"] = [*chains[evidence], is_active]
                    extra["detail"] = (
                        "目标为玩家时读取玩家异常状态，目标为怪物时检查对应两项 _State 是否至少一项等于 1。"
                    )
                else:
                    summary = "当前目标（怪物）处于 " + label
                    extra["detail"] = "目标为怪物时读取对应的怪物状态。"
            branches.append(
                combined(
                    "all",
                    compare("selected_target_key_type", 1, source=selected),
                    runtime(
                        "selected_enemy_context_ready", FIELDS["selected_enemy_ready"]
                    ),
                    enemy,
                )
            )
        expression = combined("all", guard, combined("any", *branches))
    elif key == "cCheckStateSignTyoe":
        evidence = "state_sign"
        name = enum_name(argument["_EditArg"])
        expression = combined(
            "all", guard, compare("self_state_sign", name, source=STATE_SIGN_SOURCE)
        )
        summary = "状态信号：" + STATE_SIGN_LABELS.get(name, name)
    elif key == "cCheckTargetStatus":
        if (
            enum_number(argument["_EditCategory"]) != 2
            or enum_number(typed(argument["BadConditions"])[1]["_EditArg"]) != 4
        ):
            return None
        evidence = "target_stun"
        player = combined(
            "all",
            compare("selected_target_key_type", 0, source=selected),
            runtime(
                "selected_hunter_context_valid",
                "由选中键查询玩家 Context 且其角色模块存在",
            ),
            runtime(
                "selected_hunter_stun_active",
                FIELDS["hunter_stun"],
            ),
        )
        enemy = combined(
            "all",
            compare("selected_target_key_type", 1, source=selected),
            runtime(
                "selected_enemy_context_enabled",
                FIELDS["enemy_enabled"],
            ),
            combined(
                "any",
                compare(
                    "selected_enemy_condition_state:15",
                    1,
                    source=FIELDS["enemy_condition_15"],
                ),
                compare(
                    "selected_enemy_condition_state:16",
                    1,
                    source="cEmModuleConditions._Conditions[16]._State；isActive(15) 实际也检查此项",
                ),
            ),
        )
        expression = combined("all", guard, combined("any", player, enemy))
        summary = "当前目标处于眩晕状态"
    elif key == "cCheckGimmickReactionType":
        evidence = "gimmick_reaction"
        name = enum_name(argument["_EditType"])
        # ReactionGm.TargetReactableGmInterface.get_ReactionType() == argument;
        # no reacting gimmick returns false, written as the value NONE.
        expression = combined(
            "all",
            guard,
            compare(
                "gimmick_reaction_type",
                name,
                source="cEmModuleReactionGm.TargetReactableGmInterface.get_ReactionType()；对象为空时记为 NONE",
            ),
        )
        summary = "正在反应的机关类型为 " + name
    elif key == "cCheckObstacleClimbHeight":
        evidence = "obstacle_climb_height"
        # cEnemyContext.Obstacle (+0x1f0): ObstacleType (+0x68) == STEP_UP_WALL
        # and StepClimbHeight (+0x80) > the .rdata constant 20.0 (1.42.0.2).
        expression = combined(
            "all",
            guard,
            self_valid,
            runtime(
                "self_obstacle_step_up_wall_climb",
                "cEnemyContext.Obstacle.ObstacleType == STEP_UP_WALL 且 StepClimbHeight > 20.0",
            ),
        )
        summary = "前方障碍为 STEP_UP_WALL 且 StepClimbHeight > 20"
        extra["sceneInput"] = "obstacle_climb_height"
    elif key == "cCheckRidingParts":
        evidence = "riding_parts"
        guid = scalar(argument["_EditPartsGuid"])
        # EmParamParts.getPartsIndex(guid) -> cEmModuleRide._RidePartsInfos
        # entry; true when its Rider key is set (category != -1, index >= 0).
        expression = combined(
            "all",
            guard,
            runtime(
                f"riding_part:{guid}",
                "该部位的 cEmModuleRide.cInfo.Rider 类别不为 -1 且索引 ≥ 0",
            ),
        )
        name = _part_name(resources, enemy_id, guid) or guid[:8]
        summary = f"有骑乘者骑在{name}上"
        extra["sceneInput"] = "riding_part"
    elif key == "cCheckBreakParts":
        evidence = "break_parts"
        mode = enum_number(value=argument["_EditType"])
        modes = {
            row["field"]: row["value"] for row in receipt()["breakPartsEnumChecks"]
        }
        if mode not in modes.values():
            return None
        check_all = mode == modes["BREAK_ALL"]
        extra["semanticEvidence"] = [
            {field: row[field] for field in EVIDENCE_KEYS}
            for row in receipt()["evidence"][evidence]
            if check_all or method_stem(name=row["method"]) != "get_IsBreakAll"
        ]
        guid = scalar(value=argument["_EditBreakPartsGuid"])
        lookup = f"parts_lookup:{guid}"
        expression = combined(
            "all",
            guard,
            runtime(
                lookup + ":has_value",
                "cSelectBreakPartsArg.getBreakPartsIndex 返回的可选索引标志；资源未就绪时受原生权限检查限制",
            ),
            dict(
                kind="compare",
                operator="lt",
                left=runtime(
                    lookup + ":index", "对该参数运行时 PartsParam 的 GUID 查询所得索引"
                ),
                right=runtime(
                    "self_parts_break_index_count",
                    FIELDS["parts_break_count"],
                ),
            ),
            runtime(
                lookup + ":record_found",
                "在 Parts 破坏记录数组中查找 Index 与上述索引相等的记录；无匹配返回假",
            ),
            compare(
                lookup + ":break_count",
                0,
                "gt",
                source=FIELDS["parts_record_break_count"],
            ),
        )
        if check_all:
            expression["items"].append(
                dict(
                    kind="compare",
                    operator="ge",
                    left=runtime(
                        key=lookup + ":break_count",
                        source=FIELDS["parts_record_break_count"],
                    ),
                    right=runtime(
                        key=lookup + ":max_break_count",
                        source="匹配破坏记录的 _MaxBreakCount",
                    ),
                )
            )
        # A variant can import a base monster's table and its argument settings.
        table = resources.read(relative=node["sourceResource"])
        bank_path = resources.reference(wrapper=table["_OrderBank"])
        bank = resources.read(relative=bank_path)
        settings = [
            setting
            for kind, setting in map(typed, bank["_CommandArgumentSettingList"])
            if kind == "app.btable.EmCommonCommand.cPartsArgSetting"
        ]
        if len(settings) != 1:
            raise ValueError(
                f"{bank_path} 的 cPartsArgSetting 匹配到 {len(settings)} 项"
            )
        parts = settings[0]["_ParamParts"]
        name = "指定部位"
        if parts is not None:
            path = resources.reference(wrapper=parts)
            body = resources.read(relative=path)
            records = typed(value=body["_PartsBreakArray"])[1]["_DataArray"]
            matches = [
                (i, definition)
                for i, (_, definition) in enumerate(iterable=map(typed, records))
                if definition["_InstanceGuid"] == guid
            ]
            if len(matches) != 1:
                return None
            index, definition = matches[0]
            name = resources.part_name(parts_type=definition["_PartsType"])
            extra["partBinding"] = dict(
                source=path,
                guid=guid,
                index=index,
                definition=definition,
                scope="名称绑定来自本怪物资源；判断索引仍由运行时 PartsParam 的 GUID 查询确定",
            )
        summary = f"{name}的破坏次数 > 0" + (" 且达到上限" if check_all else "")
    else:
        return None
    return dict(
        expression=expression,
        summary=summary,
        semanticStatus="reviewed_native_semantics",
        semanticEvidence=deepcopy(
            extra.pop("semanticEvidence", receipt()["evidence"][evidence])
        ),
        **extra,
    )
