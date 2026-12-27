"""Reviewed navigation guards; unresolved physical filters stay explicit.

Inputs name query outputs and individual native fields, never the final command
or EnemyUtil result. The Boolean bit inputs are snapshots of the named raw bit,
not a substitute for running the whole condition helper.
"""

import json
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
from ..native.unfair import unfair_receipt
from ..config import (
    EVIDENCE_DIR,
    COMMON_COMMAND_PREFIX,
    CONDITION_FIELDS as FIELDS,
    OCCLUSION_QUERY,
    UNFAIR_ROUTINE_COMMAND,
)
from .values import MissingState, enum_number, scalar
from .expressions import runtime, compare, combined, invert


@lru_cache(maxsize=1)
def receipt():
    return json.loads(
        Path(EVIDENCE_DIR / "navigation_condition_evidence.v1.json").read_text(
            encoding="utf-8"
        )
    )


def bit(member, index):
    return runtime(
        f"destination_wall:{member}:bit:{index}",
        f"本次 getWallInfoNearVector 输出 WALL_INFO._Data.{member} 的 bit {index}；原始位值",
    )


def category(value, operator="eq"):
    return compare(
        "self_basic_category",
        value,
        operator,
        source=FIELDS["category"],
    )


def destination_relation(argument):
    relation = enum_number(argument["_EditType"])
    if relation not in (0, 1):
        return None
    source = "本次目标/Nullable 覆盖位置减去 holder.Transform.Pos 的 vec3"
    prefix = [
        runtime(
            "self_target_context_valid",
            FIELDS["target_context_nav"],
        ),
        runtime(
            "destination_nav_query_succeeded",
            FIELDS["nav_query"],
        ),
        runtime(
            "self_target_module_valid",
            FIELDS["target_module"],
        ),
        combined(
            "any",
            runtime(
                "destination_override_has_value",
                FIELDS["override_position"],
            ),
            runtime(
                "destination_target_position_has_value",
                FIELDS["target_position"],
            ),
        ),
        runtime(
            "destination_wall_query_succeeded",
            FIELDS["wall_query"],
        ),
        invert(bit("_NaviAttribute", 3)),
        compare(
            "destination_wall_distance",
            0,
            "ge",
            source="WALL_INFO._Data._Dist；不把查询距离当高度阈值",
        ),
        dict(
            kind="compare",
            operator="le",
            left=runtime("destination_wall_distance", "WALL_INFO._Data._Dist"),
            right=runtime(
                "destination_displacement_length",
                source + "的长度；原生 sqrt(x²+y²+z²)",
            ),
        ),
    ]
    if relation == 1:
        classification = combined(
            "any",
            bit("_Attribute1", 4),
            combined("all", category(0), bit("_MaskBits", 8)),
            combined("all", category(0, "ne"), bit("_MaskBits", 13)),
        )
        detail = "LOW 要求目标位移Y严格小于0；墙属性位或按大型/其他怪物分类选择的 MaskBits 也必须匹配。查询失败、禁止导航属性或墙距离越界均返回假。"
    else:
        classification = combined(
            "any",
            combined("all", category(0), bit("_NaviAttribute", 5)),
            combined("all", category(1), bit("_NaviAttribute", 6)),
            bit("_Attribute1", 1),
            bit("_Attribute1", 8),
            bit("_Attribute1", 9),
            combined(
                "all",
                compare(
                    "self_current_area_no",
                    2,
                    source=FIELDS["area_no"],
                ),
                compare(
                    "self_current_stage_no",
                    0,
                    source=FIELDS["stage_no"],
                ),
                combined("any", bit("_Attribute1", 7), bit("_MaskBits", 31)),
                dict(
                    kind="unknown",
                    reason=FIELDS["terrain_fallback"],
                ),
            ),
        )
        detail = "HIGH 常规路径按怪物分类、导航属性与墙属性检查；只有这些路径均不成立时才进入特定区域的物理回退。所有成功路径都要求目标位移Y严格大于0。未把回退命中简化成最终布尔输入。"
    expression = combined(
        "all",
        *prefix,
        classification,
        compare(
            "destination_displacement_y",
            0,
            "gt" if relation == 0 else "lt",
            source=source + "的Y分量",
        ),
    )
    return dict(
        expression=expression,
        summary=(
            "目标在自身上方且地形检查满足高处条件"
            if relation == 0
            else "目标在自身下方且地形检查满足低处条件"
        ),
        semanticStatus=(
            "reviewed_partial_native_semantics"
            if relation == 0
            else "reviewed_native_semantics"
        ),
        semanticEvidence=deepcopy(receipt()["evidence"]["destination_relation"]),
        detail=detail,
        queryContract=deepcopy(receipt()["queryContracts"]["destination_relation"]),
    )


def unfair_area_relation(special, area_limit):
    """Compare the monster's area with the hunter's bitset or the point query."""

    def current_area(value, operator="eq"):
        return compare(
            key="self_current_area_no",
            value=value,
            operator=operator,
            source=FIELDS["area_no_unfair"],
        )

    source = "目标猎人 FieldAreaInfo._MergedAreaBit_EnemyCombatArea"
    special_bit = runtime(
        key="selected_hunter_combat_area_bit_special",
        source=source + f" 的 bit {special}",
    )
    in_special = current_area(value=special)
    # BT on a 64-bit register masks the index to six bits. If the two
    # indices alias, the bit cannot be both clear and set on the same read.
    same_bit = combined(
        "any",
        *(
            current_area(value=index)
            for index in range(
                special,
                area_limit,
                64,
            )
        ),
    )
    near_area = combined(
        "any",
        combined(
            "all",
            in_special,
            invert(item=special_bit),
        ),
        combined(
            "all",
            invert(item=same_bit),
            special_bit,
            invert(
                item=combined(
                    "all",
                    current_area(
                        value=0,
                        operator="ge",
                    ),
                    current_area(
                        value=area_limit,
                        operator="lt",
                    ),
                    runtime(
                        key="selected_hunter_combat_area_bit_current",
                        source=source + " 的 bit (怪物当前区域编号 & 63)",
                    ),
                )
            ),
        ),
    )
    queried_special = compare(
        key="unfair_point_combat_area_no",
        value=special,
        source="EnemyManager.getAreaNoNearPoint(检测点, 当前地图) 的战斗区域编号",
    )
    far_area = combined(
        "any",
        combined(
            "all",
            invert(item=in_special),
            queried_special,
        ),
        combined(
            "all",
            in_special,
            invert(item=queried_special),
        ),
    )
    return near_area, far_area


def unfair_qualification(constants):
    """Specialize checkTargetCharaUnfair to the command's actual arguments."""
    near = compare(
        key="unfair_ground_transform_distance_squared",
        value=constants["distanceSquared"],
        operator="lt",
        source="检测点与目标猎人 Transform.Pos 的三维距离平方，按原生单精度顺序计算",
    )
    transform = runtime(
        key="selected_hunter_transform_valid",
        source="目标猎人的 GameObject.Transform 存在",
    )
    ground = runtime(
        key="selected_hunter_ground_info_exists",
        source="目标猎人的 GroundInfo 存在",
    )
    error = dict(
        kind="unknown",
        reason="此路径需要读取目标猎人的 Transform.Pos，GameObject 或 Transform 缺失时原生调用异常",
    )
    special_areas = []
    for stage, special in constants["specialAreas"]:
        near_area, far_area = unfair_area_relation(
            special=special,
            area_limit=constants["combatAreaLimit"],
        )
        special_areas.append(
            combined(
                "all",
                compare(
                    key="self_current_stage_no",
                    value=stage,
                    source=FIELDS["stage_no_unfair"],
                ),
                combined(
                    "any",
                    combined(
                        "all",
                        transform,
                        near,
                        near_area,
                    ),
                    combined(
                        "all",
                        transform,
                        invert(item=near),
                        far_area,
                    ),
                    combined(
                        "all",
                        invert(item=transform),
                        error,
                    ),
                ),
            )
        )
    first = runtime(
        key="unfair_voxel_first_query_succeeded",
        source="第一次 getDataInfoForNav 返回值，检测点优先使用 GroundInfo.Pos，缺失时使用 Transform.Pos",
    )
    terrain = combined(
        "any",
        invert(item=first),
        combined(
            "all",
            first,
            combined(
                "any",
                combined(
                    "all",
                    compare(
                        key="self_basic_category",
                        value=2,
                        operator="ne",
                        source="cEnemyContext.Basic.Category 不等于 ANIMAL",
                    ),
                    runtime(
                        key="unfair_voxel_first_nav_attr:10",
                        source="第一次查询命中的导航节点属性 bit10 AI_MAP_ANIMAL_ONLY",
                    ),
                ),
                runtime(
                    key="unfair_voxel_hill_and_em_navi_ng",
                    source="第一次查询后 getVoxelDataRW 返回的首字节 bit7 PQS_HILL_AND_EM_NAVI_NG",
                ),
                combined(
                    "all",
                    runtime(
                        key="unfair_voxel_second_query_succeeded",
                        source="第二次 getDataInfoForNav 的返回值，检测点相同，参数为 10、5、1",
                    ),
                    runtime(
                        key="unfair_voxel_second_nav_attr:27",
                        source="第二次查询命中的导航节点属性 bit27 AI_MAP_ANIMAL_TRAIL",
                    ),
                ),
                *special_areas,
            ),
        ),
    )
    source_valid = combined(
        "any",
        ground,
        transform,
    )
    return combined(
        "any",
        combined(
            "all",
            runtime(
                key="selected_hunter_base_action_exists",
                source="目标猎人的 BaseActionController.CurrentAction 存在",
            ),
            runtime(
                key="selected_hunter_base_action_is_hunter_action",
                source="当前基础动作通过 cHunterActionBase 类型检查",
            ),
            runtime(
                key="selected_hunter_action_attr:29",
                source="当前基础动作 _Attr 中的 ACTION_ATTR.TARZAN_ATTACH 位",
            ),
        ),
        combined(
            "all",
            source_valid,
            terrain,
        ),
        combined(
            "all",
            invert(item=source_valid),
            error,
        ),
    )


def unfair_inputs(stages, areas, constants):
    definitions = {
        "selected_target_key_unique_high_bit_clear": "首个目标的玩家访问键有效",
        "self_permanent_flag:144": "怪物已永久禁用特殊应对检查",
        "self_continue_flag:144": "怪物已持续禁用特殊应对检查",
        "unfair_disable_area_manager_valid": "能取得禁用区域表所需的怪物管理信息",
        "selected_hunter_base_action_exists": "目标猎人有当前基础动作",
        "selected_hunter_base_action_is_hunter_action": "当前基础动作属于猎人动作",
        "selected_hunter_action_attr:29": "目标猎人当前基础动作带有绳索摆荡属性",
        "selected_hunter_ground_info_exists": "目标猎人有地面位置信息",
        "selected_hunter_transform_valid": "能取得目标猎人的角色位置",
        "unfair_voxel_first_query_succeeded": "第一次导航查询找到检测点",
        "unfair_voxel_first_nav_attr:10": "第一次查询命中的导航节点仅供动物使用",
        "unfair_voxel_hill_and_em_navi_ng": "第一次查询命中的体素带有坡地与怪物导航受限标记",
        "unfair_voxel_second_query_succeeded": "第二次导航查询找到检测点",
        "unfair_voxel_second_nav_attr:27": "第二次查询命中的导航节点属于兽道",
        "selected_hunter_combat_area_bit_current": "目标猎人的战斗区域包含怪物当前区域",
        "selected_hunter_combat_area_bit_special": "目标猎人的战斗区域包含当前地图的特殊区域",
    }
    result = {
        key: dict(
            label=label,
            boolean=True,
        )
        for key, label in definitions.items()
    }
    result["selected_hunter_combat_area_bit_special"][
        "hint"
    ] = "ST103 为 17 区，ST106 为 4 区。"
    result["self_current_stage_no"] = dict(
        label="怪物所在地图编号",
        options=[
            dict(
                label=name,
                value=value,
            )
            for name, value in stages.items()
            if name.startswith("ST") and name[2:].isdigit()
        ],
    )
    # The native comparisons also include invalid and aliased area numbers.
    # Only expose the real map areas as choices.
    result["self_current_area_no"] = dict(
        label="怪物所在区域编号",
        options=[
            dict(
                label=str(object=area),
                value=area,
            )
            for area in areas
        ],
    )
    result["self_basic_category"] = dict(
        label="怪物分类",
        options=[
            dict(
                label=name,
                value=value,
            )
            for name, value in (("BOSS", 0), ("ZAKO", 1), ("ANIMAL", 2))
        ],
    )
    distance = constants["distanceSquared"]
    result["unfair_ground_transform_distance_squared"] = dict(
        label="检测点与目标猎人角色位置的距离平方",
        number=True,
        min=0,
        max=None,
        unit="游戏坐标单位的平方",
        options=[
            dict(
                label=f"0 ≤ x < {distance:g}",
                value=dict(
                    min=0,
                    max=distance,
                    minClosed=True,
                    maxClosed=False,
                ),
            ),
            dict(
                label=f"x ≥ {distance:g}",
                value=dict(
                    min=distance,
                    max=None,
                    minClosed=True,
                    maxClosed=False,
                ),
            ),
        ],
    )
    low, high = sorted(area for _, area in constants["specialAreas"])
    minimum, maximum = -(1 << 31), (1 << 31) - 1
    result["unfair_point_combat_area_no"] = dict(
        label="检测点附近的战斗区域编号",
        number=True,
        min=minimum,
        max=maximum,
        options=[
            dict(
                label=f"x < {low}",
                value=dict(
                    min=minimum,
                    max=low,
                    minClosed=True,
                    maxClosed=False,
                ),
            ),
            dict(
                label=str(object=low),
                value=low,
            ),
            dict(
                label=f"{low} < x < {high}",
                value=dict(
                    min=low,
                    max=high,
                    minClosed=False,
                    maxClosed=False,
                ),
            ),
            dict(
                label=str(object=high),
                value=high,
            ),
            dict(
                label=f"x > {high}",
                value=dict(
                    min=high,
                    max=maximum,
                    minClosed=False,
                    maxClosed=True,
                ),
            ),
        ],
    )
    return result


def unfair_guard(disabled, constants):
    matches = []
    for stage, area in disabled:
        entry = compare(
            key="self_current_stage_no",
            value=stage,
            source=FIELDS["stage_no_unfair"],
        )
        if area >= 0:
            entry = combined(
                "all",
                entry,
                compare(
                    key="self_current_area_no",
                    value=area,
                    source=FIELDS["area_no_unfair"],
                ),
            )
        matches.append(entry)
    guards = [
        compare(
            key="selected_target_key_type",
            value=0,
            source="Target.getTarget(true, FIRST) 仅在首目标为 CHARA 时返回相应键，要求 Category 为 PLAYER",
        ),
        runtime(
            key="selected_target_key_unique_high_bit_clear",
            source=FIELDS["unique_index_mask"],
        ),
        runtime(
            key="selected_hunter_lookup_found",
            source=FIELDS["hunter_lookup"],
        ),
        runtime(
            key="selected_hunter_character_valid",
            source=FIELDS["hunter_character"],
        ),
        invert(
            item=runtime(
                key="self_permanent_flag:144",
                source="cEnemyContext._PermanentFlag 中 DISABLE_CHECK_UNFAIR 位",
            )
        ),
        invert(
            item=runtime(
                key="self_continue_flag:144",
                source="cEnemyContext.ContinueFlag 中 DISABLE_CHECK_UNFAIR 位",
            )
        ),
    ]
    if matches:
        guards.append(
            invert(
                item=combined(
                    "all",
                    runtime(
                        key="unfair_disable_area_manager_valid",
                        source="按怪物自身键取得的管理信息通过有效性检查，可读取 Insurance.UnfairDisableArea",
                    ),
                    combined(
                        "any",
                        *matches,
                    ),
                )
            )
        )
    context = runtime(
        key="self_target_context_valid",
        source=FIELDS["target_context_unfair"],
    )
    return combined(
        "any",
        combined(
            "all",
            context,
            *guards,
            unfair_qualification(constants=constants),
        ),
        combined(
            "all",
            invert(item=context),
            dict(
                kind="unknown",
                reason="命令工作引用的目标上下文缺失，无法正常取得首个目标",
            ),
        ),
    )


# Raw inputs of the voxel terrain commands (queryContracts.voxel_terrain).
HEIGHT = runtime(
    "distance:2:0",
    "get_TargetPosition.y − ThisObject.Transform 位置的 y（cCheckDistance 高度轴的同一个量）",
)
VOXEL_READY = runtime(
    "voxel_manager_valid",
    "全局 VoxelDataManager 实例存在，且其 +0x10 不为空",
)
VOXEL_INFO = runtime(
    "voxel_self_info_found",
    "本次 getDataInfoEmAuto（ContextHolder.Transform._Position）的返回值",
)


def terrain_rise(argument):
    """cCheckRise: the target is at least CheckHeight above, unless the voxel
    ceiling over the monster is lower than that height.

    Native (0x146e50cb0): h = target.y − self.y; the check continues when
    CheckHeight <= h or the compare is unordered; Stage 1 Area 6 is false;
    a missing voxel manager or a failed query is true; with
    v = float(double(info._Pos.y) + double(getCeilingDist) − double(position.y))
    the result is false only when v > 0 and h > v.
    """
    height = scalar(argument.get("_CheckHeight"))
    if type(height) not in (int, float):
        return None
    clearance = runtime(
        "voxel_ceiling_clearance",
        "float(double(DATA_INFO._Pos.y) + double(getCeilingDist(DATA_INFO)) − "
        "double(ContextHolder.Transform._Position.y))；原生以双精度计算后转单精度",
    )
    return combined(
        "all",
        invert(compare("distance:2:0", float(height), "lt", source=HEIGHT["source"])),
        invert(
            combined(
                "all",
                compare("self_current_stage_no", 1, source=FIELDS["stage_no"]),
                compare("self_current_area_no", 6, source=FIELDS["area_no"]),
            )
        ),
        combined(
            "any",
            invert(VOXEL_READY),
            invert(VOXEL_INFO),
            invert(
                dict(
                    kind="compare",
                    operator="gt",
                    left=clearance,
                    right=dict(kind="constant", value=0.0),
                )
            ),
            invert(dict(kind="compare", operator="gt", left=HEIGHT, right=clearance)),
        ),
    )


def terrain_to_destination():
    """cCheckTerrainToDestination (0x1476150f0).

    Needs the voxel manager, a found DATA_INFO and no wall on the way. When
    the monster is not below the target (!(self.y <= target.y)), the result
    is info._Pos.y <= target.y (setbe: also when unordered); otherwise it is
    ceiling < 0 or info._Pos.y + ceiling >= target.y (negated compares, so an
    unordered value also passes).
    """
    target_y = runtime("target_position_y", "get_TargetPosition 的 y 分量")
    info_y = runtime("voxel_self_info_y", "本次 DATA_INFO._Pos.y")
    ceiling = runtime("voxel_ceiling_distance", "getCeilingDist(DATA_INFO) 的返回值")
    ceiling_y = runtime(
        "voxel_ceiling_y", "DATA_INFO._Pos.y + getCeilingDist(DATA_INFO)（单精度相加）"
    )
    below = compare("distance:2:0", 0.0, "ge", source=HEIGHT["source"])
    return combined(
        "all",
        VOXEL_READY,
        VOXEL_INFO,
        invert(
            runtime(
                "voxel_wall_blocks_target",
                "本次 isBlockByWall(DATA_INFO, 目标−自身位置, 其水平长度) 的返回值",
            )
        ),
        combined(
            "any",
            combined(
                "all",
                invert(below),
                invert(
                    dict(kind="compare", operator="gt", left=info_y, right=target_y)
                ),
            ),
            combined(
                "all",
                below,
                combined(
                    "any",
                    invert(
                        dict(
                            kind="compare",
                            operator="ge",
                            left=ceiling,
                            right=dict(kind="constant", value=0.0),
                        )
                    ),
                    invert(
                        dict(
                            kind="compare",
                            operator="lt",
                            left=ceiling_y,
                            right=target_y,
                        )
                    ),
                ),
            ),
        ),
    )


def occlusion_hits(context):
    """Evaluate the native loop over ray hits, with raw keys and gimmick IDs.

    A hit's key is the output of TargetAccessKeyUtil.makeTargetAccessKey, rather
    than an invented collider classification. A found gimmick can be passed
    through only when its actual GmId occurs in _OccludedCheckThroughGmIDs.
    """
    if "destination_occlusion_ray_hits" not in context:
        raise MissingState("缺少本次 TERRAIN_EM_SIGHT 射线命中列表")
    hits = context["destination_occlusion_ray_hits"]
    if not isinstance(hits, list):
        raise MissingState("射线命中列表无效")
    unknown = None
    for hit in hits:
        try:
            if not isinstance(hit, dict) or type(hit.get("key_category")) is not int:
                raise MissingState("命中对象缺少原生 TARGET_ACCESS_KEY.Category")
            if hit["key_category"] != 4:
                return True
            if type(hit.get("key_unique_index")) is not int:
                raise MissingState("GIMMICK 命中缺少原生 UniqueIndex")
            special = context.get("occlusion_special_gimmick_unique_index")
            if type(special) is not int:
                raise MissingState(FIELDS["special_gimmick_missing"])
            if hit["key_unique_index"] == special:
                return True
            if type(hit.get("gimmick_lookup_found")) is not bool:
                raise MissingState("缺少本次 getGimmickUniqueIndex 的对象查找结果")
            if not hit["gimmick_lookup_found"]:
                return True
            if type(hit.get("gimmick_game_object_valid")) is not bool:
                raise MissingState("缺少查到的 GimmickBaseApp.GameObject 有效性")
            if not hit["gimmick_game_object_valid"]:
                return True
            gimmick_id = hit.get("gimmick_id")
            through = context.get("self_occluded_check_through_gimmick_ids")
            if type(gimmick_id) is not int or not isinstance(through, list):
                raise MissingState("缺少实际 GmId 或 Target._OccludedCheckThroughGmIDs")
            if any(type(value) is not int for value in through):
                raise MissingState("遮挡穿透列表不是原生 GimmickDef.ID 数组")
            if gimmick_id not in through:
                return True
        except MissingState as error:
            unknown = error
    if unknown is not None:
        raise unknown
    return False


def recover_navigation_condition(node, *, resources=None):
    command = node.get("commandType", node.get("expectedCommandType", ""))
    if not command.startswith(COMMON_COMMAND_PREFIX):
        return None
    name = command.rsplit(".", 1)[-1]
    guard = runtime(
        "enemy_command_work_valid",
        FIELDS["command_work_valid_short"],
    )
    if name == "cCheckDestinationRelation":
        result = destination_relation(node["argument"])
        if result is not None:
            result["expression"] = combined("all", guard, result["expression"])
        return result
    if name == "cCheckRise":
        expression = terrain_rise(node.get("argument") or {})
        if expression is None:
            return None
        return dict(
            expression=combined("all", guard, expression),
            summary="目标比自身高出指定高度，且头顶空间允许升高",
            semanticStatus="reviewed_native_semantics",
            semanticEvidence=deepcopy(receipt()["evidence"]["terrain_rise"]),
            detail="目标与自身的高度差须不小于参数 CheckHeight；Stage 1 Area 6 恒为假。体素管理器或体素查询不可用时为真；否则只有头顶净空大于 0 且小于高度差时为假。距离单位未核实。",
            queryContract=deepcopy(receipt()["queryContracts"]["voxel_terrain"]),
        )
    if name == "cCheckTerrainToDestination":
        return dict(
            expression=combined("all", guard, terrain_to_destination()),
            summary="自身所在体素地形允许到达目标高度",
            semanticStatus="reviewed_native_semantics",
            semanticEvidence=deepcopy(receipt()["evidence"]["terrain_to_destination"]),
            detail="需要体素管理器、查到自身位置的体素信息且途中没有墙阻挡。自身高于目标时，要求体素地面不高于目标；否则要求天花板距离为负或天花板高度不低于目标。",
            queryContract=deepcopy(receipt()["queryContracts"]["voxel_terrain"]),
        )
    if command == UNFAIR_ROUTINE_COMMAND:
        proof = unfair_receipt()
        constants = proof["constants"]
        stages, areas, disabled = resources.unfair_areas()
        return dict(
            expression=combined(
                "all",
                guard,
                unfair_guard(
                    disabled=disabled,
                    constants=constants,
                ),
            ),
            summary="目标猎人是否需要特殊应对",
            semanticStatus="reviewed_partial_native_semantics",
            semanticEvidence=deepcopy(x=proof["evidence"]),
            inputDefinitions=unfair_inputs(
                stages=stages,
                areas=areas,
                constants=constants,
            ),
            queryContract=deepcopy(x=proof["queryContract"]),
            detail=(
                "先核对首个目标的玩家访问键与猎人角色。永久或持续禁用标志生效时返回假。"
                "取得有效管理信息后，按禁用表匹配地图与区域，负区域号覆盖全图。"
                "当前基础动作带有 TARZAN_ATTACH 时返回真。否则优先使用 GroundInfo.Pos，缺失时使用 Transform.Pos。"
                "首次导航查询失败、非动物命中仅供动物使用的节点、首个体素的 PQS_HILL_AND_EM_NAVI_NG 置位，"
                "或二次查询成功且命中兽道，均返回真。其余情况检查 ST103 的 17 区或 ST106 的 4 区。"
                "距离平方小于 0.25 时检查猎人的合并战斗区域位，否则比较检测点附近的战斗区域。"
                "需要读取的位置引用异常时保留未知。仅真分支开启特殊应对状态。"
            ),
        )
    if name == "cCheckOccludedToDest":
        selected = (
            "Target.getTarget(requireValid=True, slot=0) 的 TARGET_ACCESS_KEY.Category"
        )
        return dict(
            expression=combined(
                "all",
                guard,
                invert(
                    runtime(
                        "self_permanent_flag:128",
                        "cEnemyContext._PermanentFlag 中 DISABLE_CHECK_OCCLUDED 位",
                    )
                ),
                invert(
                    runtime(
                        "self_continue_flag:128",
                        "cEnemyContext.ContinueFlag 中 DISABLE_CHECK_OCCLUDED 位",
                    )
                ),
                combined(
                    "any",
                    *(
                        compare("selected_target_key_type", value, source=selected)
                        for value in (0, 1, 2, 4, 5)
                    ),
                ),
                compare(
                    "occlusion_ray_length_squared",
                    2500.0,
                    "lt",
                    source=FIELDS["occlusion_length"],
                ),
                dict(
                    kind="predicate",
                    predicate=dict(
                        status="verified",
                        kind="occlusion_hits",
                        values={},
                        summary="TERRAIN_EM_SIGHT至少有一项命中未被GIMMICK穿透列表过滤",
                    ),
                ),
            ),
            summary="目标与自身之间存在未被过滤的遮挡物",
            semanticStatus="reviewed_native_semantics",
            semanticEvidence=deepcopy(receipt()["evidence"]["occluded"]),
            detail="禁用遮挡检查的永久/持续标志均返回假；射线检测范围严格小于50的距离平方，命中物还需通过GIMMICK过滤。距离单位未核实。",
            queryContract=dict(
                queryType=OCCLUSION_QUERY["queryType"],
                queryTypeValue=33,
                targetKeysAccepted=[0, 1, 2, 4, 5],
                rayLengthSquaredLimit=2500.0,
                comparison="strictly_less",
                specialGimmickIndexGlobal=OCCLUSION_QUERY["specialGimmickIndexGlobal"],
                throughIdField=OCCLUSION_QUERY["throughIdField"],
                hitKeySource=OCCLUSION_QUERY["hitKeySource"],
                scope="只计算已知原始查询结果的分支；不模拟物理场景或读取_IsOccludedToDest作为命令结果",
            ),
        )
    return None
