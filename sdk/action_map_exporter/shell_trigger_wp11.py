"""Native Wp11 (Bow) shell selector, action-emitter, and Tsugiya child tracer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import json
import struct
from typing import Any

from iced_x86 import (
    FlowControl,
    Instruction,
    MemorySize,
    Mnemonic,
    OpKind,
    Register,
)

from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionSeed, Il2CppMethod, ShellEntryRecord
from .pe import PeImage
from .shell_trigger_common import (
    NativeCodeCache,
    ShellGraph,
    find_enum_names,
    find_enum_values,
    find_field_offset,
    find_field_offset_in_lineage,
    find_method_va,
    full_reg,
    immediate_operand,
    make_shell_condition,
    method_stem,
    parse_enum_pair,
    read_rdata_bytes,
    resolve_action_methods,
    resolve_ctor_chain,
    written_full_regs,
)

HANDLING_TYPE = "app.cHunterWp11Handling"
WEAPON_HANDLING_BASE = "app.cHunterWeaponHandlingBase"
HUNTER_TYPE = "app.HunterCharacter"
ARROW_TYPE_ENUM = "app.Wp11Def.ARROW_TYPE"
CHARGE_LV_ENUM = "app.Wp11Def.CHARGE_LV"
FLAG_GROUP_TYPE = "ace.cSafeContinueFlagGroup"
CONTINUE_FLAG = "app.HunterDef.CONTINUE_FLAG"
CHILD_COMP = "app.mcShellCallChildShell"
CUSTOM_INDEX = "app.AppShellDef.CUSTOM_INDEX"
CUSTOM_PARAM = "app.cShellminiParamCallCustomChildShell"
PASSING_INFO = "app.cShellPassingInfo"
ACTION_PARAM = "app.user_data.Wp11ActionParam"
HOMING_PARAM = ACTION_PARAM + ".cHomingParam"
BLAST_COMP = "app.mcShellPlWp11ArrowTsugiyaBlast"
ARROW_PARAM = "app.cShellminiParamPlWp11Arrow"
ARROW_COMP = "app.mcShellPlWp11Arrow"
TSUGIYA_ATTACH_COMP = "app.mcShellPlWp11ArrowTsugiyaAttach"
SHOT_BASE_TYPE = "app.Wp11Action.cShotBase"
SUB_SHOT_TYPE = "app.Wp11SubAction.cShot"

EXTRA_TYPES_WP11: set[str] = {
    HANDLING_TYPE,
    WEAPON_HANDLING_BASE,
    HUNTER_TYPE,
    ARROW_TYPE_ENUM,
    CHARGE_LV_ENUM,
    "app.Wp11Shell.FixedID",
    FLAG_GROUP_TYPE,
    CONTINUE_FLAG,
    CHILD_COMP,
    CUSTOM_INDEX,
    CUSTOM_PARAM,
    PASSING_INFO,
    ACTION_PARAM,
    HOMING_PARAM,
    BLAST_COMP,
    ARROW_PARAM,
    TSUGIYA_ATTACH_COMP + ".cAttachInfo",
    "ace.mcShellCallChildShellBase",
    "ace.mcShellBase",
    "ace.ShellBase",
    "ace.TIMER",
    "app.cShellShootingInfo",
    ARROW_COMP,
    TSUGIYA_ATTACH_COMP,
    SHOT_BASE_TYPE,
    SUB_SHOT_TYPE,
    "app.Wp11Action.cShotMaxLv",
    "app.Wp11Action.cJumpShot",
    "app.Wp11Action.cChargeStepBase",
    "app.Wp11Action.cSpecialShot",
}

_WP11_NAMESPACES = ("app.Wp11Action.", "app.Wp11SubAction.")
_VOLATILE_REGS = frozenset(
    {
        Register.RAX,
        Register.RCX,
        Register.RDX,
        Register.R8,
        Register.R9,
        Register.R10,
        Register.R11,
    }
)
_ALLOWED_ARROW_SHELL_TYPES = frozenset(
    {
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
)


@dataclass(frozen=True, slots=True)
class _SelectorOutcome:
    shell_index: int
    charge_level: int | None
    is_homing: bool | None
    boost_active: bool | None


@dataclass(frozen=True, slots=True)
class _BowShotSpec:
    arrow_type_value: int
    arrow_type_name: str
    tsugiya_state: (
        bool | None
    )  # True=requires tsugiya_armed, False=excluded tsugiya_armed
    homing_modes: tuple[bool, ...]  # (False,), (True,), or (False, True)
    extra_requires: tuple[str, ...]
    method: Il2CppMethod
    call_ip: int
    source_kind: str


def scan_wp11(
    *,
    image: PeImage,
    code_cache: NativeCodeCache,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    actions: list[ActionSeed],
    graph: ShellGraph,
    vtable_bias: int,
) -> list[dict[str, Any]]:
    wp11_actions = [action for action in actions if action.scope == "Wp11"]
    if not wp11_actions:
        return []

    arrow_values = find_enum_values(
        records=records,
        enum_type=ARROW_TYPE_ENUM,
    )
    arrow_names = find_enum_names(
        records=records,
        enum_type=ARROW_TYPE_ENUM,
    )
    charge_values = find_enum_values(
        records=records,
        enum_type=CHARGE_LV_ENUM,
    )
    charge_levels = sorted(
        val
        for name, val in charge_values.items()
        if name.startswith("LV") and name[2:].isdigit()
    )
    if not charge_levels or any(
        charge_values.get(f"LV{level}") != level
        for level in range(
            1,
            len(charge_levels) + 1,
        )
    ):
        raise ValueError(f"{CHARGE_LV_ENUM} 蓄力等级缺失或顺序变化 {charge_values}")

    charge_lv_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="<ChargeLv>k__BackingField",
        expected_type=CHARGE_LV_ENUM,
    )
    tsugiya_setting_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="IsTsugiyaSetting",
        expected_type="System.Boolean",
    )
    hunter_off = find_field_offset(
        records=records,
        type_name=WEAPON_HANDLING_BASE,
        field_name="<Hunter>k__BackingField",
        expected_type=HUNTER_TYPE,
    )
    continue_flag_off = find_field_offset(
        records=records,
        type_name=HUNTER_TYPE,
        field_name="_HunterContinueFlag",
        expected_type=FLAG_GROUP_TYPE,
    )
    assert charge_lv_off is not None
    assert tsugiya_setting_off is not None
    assert hunter_off is not None
    assert continue_flag_off is not None

    selector_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="getShootShellIndex",
        params=[ARROW_TYPE_ENUM, "System.Boolean"],
        returns="System.Int32",
    )
    assert selector_va is not None

    flag_check_va = find_method_va(
        records=records,
        type_name=FLAG_GROUP_TYPE,
        method_name="check",
        params=["System.UInt32"],
        returns="System.Boolean",
    )
    boost_id = find_enum_values(
        records=records,
        enum_type=CONTINUE_FLAG,
    ).get("BOOST")

    # Locate shootShell by signature. Optional trailing parameters can vary.
    shoot_shell_entries = [
        (full_name, detail)
        for full_name, detail in (
            records.get(HANDLING_TYPE, {}).get("methods") or {}
        ).items()
        if method_stem(name=full_name) == "shootShell" and detail.get("function")
    ]
    if len(shoot_shell_entries) != 1:
        raise ValueError(
            f"{HANDLING_TYPE}.shootShell 应唯一，实际命中 {len(shoot_shell_entries)} 项"
        )
    _, shoot_shell_detail = shoot_shell_entries[0]
    shoot_shell_va = int(shoot_shell_detail["function"], 16)
    shoot_shell_params = [p.get("type") for p in shoot_shell_detail.get("params", [])]
    try:
        arrow_param_idx = shoot_shell_params.index(ARROW_TYPE_ENUM)
    except ValueError as exc:
        raise ValueError(
            f"{HANDLING_TYPE}.shootShell 参数缺少 {ARROW_TYPE_ENUM}: {shoot_shell_params}"
        ) from exc
    # Windows x64 IL2CPP ABI: RCX=ctx, RDX=this, R8=param0, R9=param1, [rsp+0x20]=param2, [rsp+0x28]=param3...
    arrow_stack_disp = (
        0x20 + (arrow_param_idx - 2) * 8 if arrow_param_idx >= 2 else None
    )
    homing_stack_disp = (
        0x20 + (arrow_param_idx - 1) * 8
        if arrow_param_idx + 1 < len(shoot_shell_params)
        and shoot_shell_params[arrow_param_idx + 1] == "System.Boolean"
        else None
    )

    shot_base_shoot_va = find_method_va(
        records=records,
        type_name=SHOT_BASE_TYPE,
        method_name="shootShell",
        required=False,
    )
    shot_base_arrow_off = find_field_offset(
        records=records,
        type_name=SHOT_BASE_TYPE,
        field_name="_ArrowType",
        expected_type=ARROW_TYPE_ENUM,
        required=False,
    )
    sub_shot_arrow_off = find_field_offset(
        records=records,
        type_name=SUB_SHOT_TYPE,
        field_name="_ArrowType",
        expected_type=ARROW_TYPE_ENUM,
        required=False,
    )

    # Execute the selector over the arrow and charge enums from this build.
    selector_code = code_cache.decode(
        address=selector_va,
        max_bytes=4096,
    )
    selector_table = _evaluate_wp11_selector(
        image=image,
        code=selector_code,
        arrow_values=arrow_values,
        charge_levels=charge_levels,
        charge_lv_off=charge_lv_off,
        hunter_off=hunter_off,
        continue_flag_off=continue_flag_off,
        flag_check_va=flag_check_va,
        boost_id=boost_id,
    )

    native = _BowNative(
        records=records,
        cache=code_cache,
        vtable_bias=vtable_bias,
    )
    tsugiya_enum_val = arrow_values["TSUGIYA"]
    handling_cast = native.handling_cast()
    tsugiya_native_proof = native.detonation_chain(
        shoot_shell_va=shoot_shell_va,
        selector_va=selector_va,
        tsugiya=tsugiya_enum_val,
        graph=graph,
        charge_levels=charge_levels,
    )

    output: list[dict[str, Any]] = []
    emitted_diagnostics: set[tuple[int, str]] = set()

    for action in wp11_actions:
        cls_name = action.class_name
        action_methods = resolve_action_methods(
            methods=methods,
            action_class=cls_name,
            allowed_prefixes=_WP11_NAMESPACES,
        )
        ctors = resolve_ctor_chain(
            methods=methods,
            action_class=cls_name,
            allowed_prefixes=_WP11_NAMESPACES,
        )

        # Find _ArrowType field offset in this action's lineage.
        arrow_off = find_field_offset_in_lineage(
            records=records,
            methods=methods,
            type_name=cls_name,
            field_name="_ArrowType",
            expected_type=ARROW_TYPE_ENUM,
        )
        if arrow_off is None:
            if SHOT_BASE_TYPE in methods.lineage(type_name=cls_name):
                arrow_off = shot_base_arrow_off
            elif cls_name == SUB_SHOT_TYPE:
                arrow_off = sub_shot_arrow_off

        # Determine if this action actually invokes shootShell (directly or via cShotBase.shootShell).
        direct_sites: list[tuple[Il2CppMethod, Instruction]] = []
        base_sites: list[tuple[Il2CppMethod, Instruction]] = []
        for m in action_methods:
            code = code_cache.decode(
                address=m.function_address,
                max_bytes=8192,
            )
            for ins in code:
                if not ins.is_call_near:
                    continue
                if ins.near_branch_target == shoot_shell_va:
                    direct_sites.append((m, ins))
                elif (
                    shot_base_shoot_va is not None
                    and ins.near_branch_target == shot_base_shoot_va
                    and m.type_name != SHOT_BASE_TYPE
                ):
                    base_sites.append((m, ins))

        # Arming or cancelling alone does not fire the arrow.
        if not direct_sites and not base_sites:
            continue

        # Collect _ArrowType stores:
        # 1) Walk ctor chain base -> derived so a derived ctor overrides its base's default.
        # 2) Union with any runtime _ArrowType writes in doEnter / doUpdate (e.g. IsTsugiyaSetting branch).
        ctor_arrow_values = _extract_ctor_arrow_type_stores(
            code_cache=code_cache,
            ctors=ctors,
            arrow_off=arrow_off,
            valid_values=set(arrow_names),
        )
        runtime_arrow_values = _extract_arrow_type_stores(
            code_cache=code_cache,
            methods_to_scan=[
                m
                for m in action_methods
                if method_stem(name=m.method_name) in ("doEnter", "doUpdate")
            ],
            arrow_off=arrow_off,
            valid_values=set(arrow_names),
        )
        field_arrow_values = ctor_arrow_values | runtime_arrow_values
        setting = native.setting_branch(
            action_methods=action_methods,
            arrow_off=arrow_off,
            setting_off=tsugiya_setting_off,
            handling_cast=handling_cast,
            tsugiya=tsugiya_enum_val,
            normal=arrow_values["NORMAL"],
        )
        if setting:
            field_arrow_values = {tsugiya_enum_val, arrow_values["NORMAL"]}
        elif tsugiya_enum_val in field_arrow_values:
            raise ValueError(f"{cls_name} 的飞射箭写入缺少对应的装设分支")

        shot_specs: list[_BowShotSpec] = []

        # Case A: Action calls cShotBase.shootShell (or inherits cShotBase.doUpdate -> cShotBase.shootShell).
        uses_shot_base = bool(base_sites) or any(
            m.type_name == SHOT_BASE_TYPE for m, _ in direct_sites
        )
        if uses_shot_base:
            rep_method, rep_ins = (
                base_sites[0]
                if base_sites
                else next(
                    pair for pair in direct_sites if pair[0].type_name == SHOT_BASE_TYPE
                )
            )
            for av in sorted(field_arrow_values):
                aname = arrow_names.get(av, "")
                if not aname or aname == "NONE":
                    continue
                tsugiya_state = av == tsugiya_enum_val if setting else None
                extra_req: tuple[str, ...] = ()
                if aname == "SPECIAL":
                    extra_req = ("full_special",)
                elif aname == "SPECIAL_SHORT":
                    extra_req = ("short_special",)
                shot_specs.append(
                    _BowShotSpec(
                        arrow_type_value=av,
                        arrow_type_name=aname,
                        tsugiya_state=tsugiya_state,
                        homing_modes=(False,) if aname == "TSUGIYA" else (False, True),
                        extra_requires=extra_req,
                        method=rep_method,
                        call_ip=rep_ins.ip,
                        source_kind=(
                            "armed_arrow_field"
                            if tsugiya_state is True
                            else "shot_base_field"
                        ),
                    )
                )

        # Case B: Action's own methods call cHunterWp11Handling.shootShell directly
        # (e.g., Wp11SubAction.cShot, cSpecialShot, cDashClimbShot, cBoostActionShot, etc.).
        own_direct_sites = [
            pair for pair in direct_sites if pair[0].type_name != SHOT_BASE_TYPE
        ]
        for m, call_ins in own_direct_sites:
            code = code_cache.decode(
                address=m.function_address,
                max_bytes=8192,
            )
            site_types, site_homing = _extract_direct_shoot_shell_args(
                code=code,
                call_ip=call_ins.ip,
                arrow_stack_disp=arrow_stack_disp,
                homing_stack_disp=homing_stack_disp,
                arrow_off=arrow_off,
                field_arrow_values=field_arrow_values,
                valid_values=set(arrow_names),
            )
            if setting:
                site_types = field_arrow_values
            elif not site_types and field_arrow_values:
                site_types = set(field_arrow_values)
            if not setting and tsugiya_enum_val in site_types:
                raise ValueError(f"{cls_name} 的飞射箭调用未绑定装设分支")
            for av in sorted(site_types):
                aname = arrow_names.get(av, "")
                if not aname or aname == "NONE":
                    continue
                tsugiya_state = av == tsugiya_enum_val if setting else None
                extra_req = ()
                if aname == "SPECIAL":
                    extra_req = ("full_special",)
                elif aname == "SPECIAL_SHORT":
                    extra_req = ("short_special",)
                homing_modes = (
                    (False,)
                    if aname == "TSUGIYA"
                    else (site_homing if site_homing else (False, True))
                )
                shot_specs.append(
                    _BowShotSpec(
                        arrow_type_value=av,
                        arrow_type_name=aname,
                        tsugiya_state=tsugiya_state,
                        homing_modes=homing_modes,
                        extra_requires=extra_req,
                        method=m,
                        call_ip=call_ins.ip,
                        source_kind="direct_shoot_shell",
                    )
                )

        if setting:
            if len({s.call_ip for s in shot_specs}) != 1 or arrow_stack_disp is None:
                raise ValueError(f"{cls_name} 的飞射箭发射调用不唯一")
            setting.update(
                native.verify_shot(
                    action_methods=action_methods,
                    shot=shot_specs[0],
                    arrow_off=arrow_off,
                    arrow_slot=arrow_stack_disp,
                    shoot_shell_va=shoot_shell_va,
                )
            )
        # Preserve distinct selector conditions for the same action.
        seen_specs: set[tuple[int, bool | None, tuple[bool, ...], tuple[str, ...]]] = (
            set()
        )
        for spec in shot_specs:
            dedup_key = (
                spec.arrow_type_value,
                spec.tsugiya_state,
                spec.homing_modes,
                spec.extra_requires,
            )
            if dedup_key in seen_specs:
                continue
            seen_specs.add(dedup_key)

            outcomes = selector_table.get(spec.arrow_type_value, [])
            if not outcomes:
                raise ValueError(f"{cls_name} 选表未确定 {spec.arrow_type_name}")

            for outcome in outcomes:
                if (
                    outcome.is_homing is not None
                    and outcome.is_homing not in spec.homing_modes
                ):
                    continue
                entry = graph.entry_by_index(
                    source_scope="Wp11",
                    entry_index=outcome.shell_index,
                )
                if entry is None:
                    raise ValueError(
                        f"Wp11 getShootShellIndex 返回不存在的弹体下标 {outcome.shell_index} "
                        f"(arrowType={spec.arrow_type_name})"
                    )
                shell_type_token = _normalize_wp11_shell_type(
                    arrow_type_name=spec.arrow_type_name,
                    fixed_name=entry.fixed_name,
                )
                if shell_type_token not in _ALLOWED_ARROW_SHELL_TYPES:
                    continue

                req: list[str] = list(spec.extra_requires)
                exc: list[str] = []
                if spec.tsugiya_state is True:
                    req.append("tsugiya_armed")
                elif spec.tsugiya_state is False:
                    exc.append("tsugiya_armed")
                if outcome.is_homing is True:
                    req.append("tsugiya_homing")
                elif outcome.is_homing is False and any(
                    o.is_homing is True for o in outcomes
                ):
                    exc.append("tsugiya_homing")
                if outcome.boost_active is True:
                    req.append("boost_active")
                elif outcome.boost_active is False:
                    exc.append("boost_active")

                base_ev = {
                    **({"settingBranch": setting} if setting else {}),
                    **(
                        {
                            "continueFlag": f"{CONTINUE_FLAG}.BOOST",
                            "flagId": boost_id,
                            "check": hex(flag_check_va),
                        }
                        if outcome.boost_active is not None
                        else {}
                    ),
                    "handling": HANDLING_TYPE,
                    "selectorMethod": "getShootShellIndex",
                    "selectorAddress": hex(selector_va),
                    "shootShellAddress": hex(shoot_shell_va),
                    "declaringType": spec.method.type_name,
                    "actionMethod": spec.method.method_name,
                    "call": hex(spec.call_ip),
                    "arrowTypeValue": spec.arrow_type_value,
                    "arrowTypeName": spec.arrow_type_name,
                    "sourceKind": spec.source_kind,
                    "entryIndex": entry.entry_index,
                    "fixedName": entry.fixed_name,
                }

                # Emit parent shell if it has a unique attack RequestSet.
                if graph.has_unique_attack_request_set(entry=entry):
                    cond = make_shell_condition(
                        trigger="shoot",
                        phase="parent",
                        shell_type=shell_type_token,
                        charge_level=outcome.charge_level,
                        requires=req,
                        excluded=exc,
                    )
                    output.append(
                        dict(
                            action=action,
                            entry=entry,
                            conditions=[cond],
                            evidence=base_ev,
                        )
                    )

                # Expand child-shell chains (Tsugiya attach -> blast, Kyokusha -> child, Parry -> ground_hit).
                _expand_wp11_children(
                    action=action,
                    parent_entry=entry,
                    parent_shell_type=shell_type_token,
                    parent_charge_level=outcome.charge_level,
                    parent_requires=req,
                    parent_excluded=exc,
                    base_evidence=base_ev,
                    graph=graph,
                    tsugiya_native_proof=tsugiya_native_proof,
                    arrow_values=arrow_values,
                    output=output,
                    emitted_diagnostics=emitted_diagnostics,
                )

    return output


def _normalize_wp11_shell_type(arrow_type_name: str, fixed_name: str) -> str:
    if arrow_type_name in _ALLOWED_ARROW_SHELL_TYPES:
        return arrow_type_name
    if fixed_name in _ALLOWED_ARROW_SHELL_TYPES:
        return fixed_name
    if "TSUGIYA_BLAST" in fixed_name:
        return "TSUGIYA_BLAST"
    if "KYOKUSHA_CHILD" in fixed_name:
        return "KYOKUSHA_CHILD"
    if "PARRY_GROUND_HIT" in fixed_name:
        return "PARRY_GROUND_HIT"
    return arrow_type_name


def _expand_wp11_children(
    *,
    action: ActionSeed,
    parent_entry: ShellEntryRecord,
    parent_shell_type: str,
    parent_charge_level: int | None,
    parent_requires: list[str],
    parent_excluded: list[str],
    base_evidence: dict[str, Any],
    graph: ShellGraph,
    tsugiya_native_proof: dict[str, Any],
    arrow_values: dict[str, int],
    output: list[dict[str, Any]],
    emitted_diagnostics: set[tuple[int, str]],
) -> None:
    info = graph.main_param_info(entry=parent_entry)
    for link in info.child_links:
        child = graph.resolve_child_hash(
            source_scope="Wp11",
            child_hash=link.child_hash,
            origin=f"Wp11[{parent_entry.entry_index}]{parent_entry.fixed_name}",
        )
        child_info = graph.main_param_info(entry=child)

        # Attachment carriers have their own lifespan and custom child links.
        if (
            link.trigger_kind == "enemy_hit"
            and not graph.has_unique_attack_request_set(entry=child)
            and child_info.child_links
        ):

            def arrow_kind(entry):
                return parse_enum_pair(
                    value=entry.mini_param(
                        class_name=ARROW_PARAM,
                        field_name="_ArrowType",
                    )
                )

            if parent_shell_type == "TSUGIYA":
                for node, expected in (
                    (parent_entry, "TSUGIYA"),
                    (child, "TSUGIYA_ATTACH"),
                ):
                    _require(
                        condition=arrow_kind(entry=node)
                        == (arrow_values[expected], expected),
                        source=node.main_param_path,
                    )
            attach_req = [*parent_requires, "parent_hit_enemy"]
            for grand in child_info.child_links:
                blast = graph.resolve_child_hash(
                    source_scope="Wp11",
                    child_hash=grand.child_hash,
                    origin=f"Wp11[{child.entry_index}]{child.fixed_name}",
                )
                if not graph.has_unique_attack_request_set(entry=blast):
                    continue
                blast_type = (
                    "TSUGIYA_BLAST"
                    if arrow_kind(entry=blast)
                    == (arrow_values["TSUGIYA_BLAST"], "TSUGIYA_BLAST")
                    else parent_shell_type
                )
                if parent_shell_type == "TSUGIYA":
                    _require(
                        condition=blast_type == "TSUGIYA_BLAST"
                        and child_info.life_sec is not None,
                        source=blast.main_param_path,
                    )
                chain_ev = {
                    **base_evidence,
                    "attachEntryIndex": child.entry_index,
                    "attachFixedName": child.fixed_name,
                    "attachMainParam": child.main_param_path,
                    "attachLifeSec": child_info.life_sec,
                    "blastEntryIndex": blast.entry_index,
                    "blastFixedName": blast.fixed_name,
                    "blastHash": grand.child_hash,
                }
                if grand.trigger_kind == "lifespan":
                    cond = make_shell_condition(
                        trigger="lifespan",
                        phase="blast",
                        shell_type=blast_type,
                        lifetime_seconds=child_info.life_sec,
                        requires=attach_req,
                        excluded=parent_excluded,
                    )
                    output.append(
                        dict(
                            action=action,
                            entry=blast,
                            conditions=[cond],
                            evidence={
                                **chain_ev,
                                "childTrigger": grand.mini_param_type,
                            },
                        )
                    )
                    if parent_shell_type != "TSUGIYA" or blast_type != "TSUGIYA_BLAST":
                        continue
                    rates = child_info.tsugiya_atk_rates
                    if len(rates) != len(tsugiya_native_proof["chargeLevels"]):
                        raise ValueError(
                            f"{child.main_param_path} 的 _TsugiyaAtkRate 与蓄力等级不一致"
                        )
                    # Both callers update the attachment timer. Expiration still
                    # creates the lifespan child, even if the new limit is zero.
                    for trigger in ("homing_hit", "involve_break"):
                        for level, rate in zip(
                            tsugiya_native_proof["chargeLevels"],
                            rates,
                            strict=True,
                        ):
                            output.append(
                                dict(
                                    action=action,
                                    entry=blast,
                                    conditions=[
                                        make_shell_condition(
                                            trigger=trigger,
                                            phase="blast",
                                            shell_type=blast_type,
                                            charge_level=level,
                                            rate=rate,
                                            requires=attach_req,
                                            excluded=parent_excluded,
                                        )
                                    ],
                                    evidence={
                                        **chain_ev,
                                        "childTrigger": grand.mini_param_type,
                                        "nativeDetonationProof": tsugiya_native_proof[
                                            trigger
                                        ],
                                    },
                                )
                            )
                elif grand.trigger_kind == "custom":
                    proof = tsugiya_native_proof["force_delete"]
                    if (
                        parent_shell_type == "TSUGIYA"
                        and blast_type == "TSUGIYA_BLAST"
                        and grand.custom_index == proof["index"]
                        and grand.custom_index_name == proof["indexName"]
                    ):
                        output.append(
                            dict(
                                action=action,
                                entry=blast,
                                conditions=[
                                    make_shell_condition(
                                        trigger="force_delete",
                                        phase="blast",
                                        shell_type=blast_type,
                                        requires=attach_req,
                                        excluded=parent_excluded,
                                    )
                                ],
                                evidence={
                                    **chain_ev,
                                    "childTrigger": grand.mini_param_type,
                                    "customIndex": grand.custom_index_name,
                                    "nativeDetonationProof": proof,
                                },
                            )
                        )
                    else:
                        reason = (
                            f"wp11_custom_child_without_verified_caller:"
                            f"{child.fixed_name}->{blast.fixed_name}"
                        )
                        diag_key = (blast.entry_index, reason)
                        if diag_key not in emitted_diagnostics:
                            emitted_diagnostics.add(diag_key)
                            output.append(
                                dict(
                                    reason=reason,
                                    entry=blast,
                                    evidence=chain_ev,
                                )
                            )
            continue

        # Case 2: Direct child attack shell (e.g. KYOKUSHA_LV* -> lifespan -> KYOKUSHA_CHILD_LV*,
        # or OBT PARRY_SHOT_LV* -> ground_hit/wall_hit/ceiling_hit/lifespan -> PARRY_GROUND_HIT_LV*).
        if not graph.has_unique_attack_request_set(entry=child):
            continue
        if link.trigger_kind == "custom":
            reason = (
                f"wp11_custom_child_without_verified_caller:"
                f"{parent_entry.fixed_name}->{child.fixed_name}"
            )
            diag_key = (child.entry_index, reason)
            if diag_key not in emitted_diagnostics:
                emitted_diagnostics.add(diag_key)
                output.append(
                    dict(
                        reason=reason,
                        entry=child,
                        evidence={
                            **base_evidence,
                            "childHash": link.child_hash,
                            "customIndex": link.custom_index_name,
                        },
                    )
                )
            continue

        child_shell_type = _normalize_wp11_shell_type(
            arrow_type_name=parent_shell_type,
            fixed_name=child.fixed_name,
        )
        if "KYOKUSHA_CHILD" in child.fixed_name:
            child_shell_type = "KYOKUSHA_CHILD"
        elif "PARRY_GROUND_HIT" in child.fixed_name:
            child_shell_type = "PARRY_GROUND_HIT"

        trig_map = {
            "lifespan": ("lifespan", "child", None, info.life_sec),
            "enemy_hit": ("enemy_hit", "child", "parent_hit_enemy", None),
            "ground_hit": ("ground_hit", "ground_blast", "parent_hit_ground", None),
            "ceiling_hit": ("ceiling_hit", "ceiling_blast", "parent_hit_ceiling", None),
            "wall_hit": ("wall_hit", "wall_blast", "parent_hit_wall", None),
        }
        mapped = trig_map.get(link.trigger_kind)
        if mapped is None:
            continue
        trig, phase, hit_req, life_val = mapped
        child_req = [*parent_requires, hit_req] if hit_req else list(parent_requires)
        cond = make_shell_condition(
            trigger=trig,
            phase=phase,
            shell_type=child_shell_type,
            charge_level=parent_charge_level,
            lifetime_seconds=life_val,
            requires=child_req,
            excluded=parent_excluded,
        )
        output.append(
            dict(
                action=action,
                entry=child,
                conditions=[cond],
                evidence={
                    **base_evidence,
                    "childTrigger": link.mini_param_type,
                    "childHash": link.child_hash,
                    "childEntryIndex": child.entry_index,
                    "childFixedName": child.fixed_name,
                },
            )
        )


def _evaluate_wp11_selector(
    *,
    image: PeImage,
    code: list[Instruction],
    arrow_values: dict[str, int],
    charge_levels: list[int],
    charge_lv_off: int,
    hunter_off: int,
    continue_flag_off: int,
    flag_check_va: int,
    boost_id: int | None,
) -> dict[int, list[_SelectorOutcome]]:
    """Bounded deterministic concrete interpreter for cHunterWp11Handling.getShootShellIndex."""
    if not code:
        raise ValueError(f"{HANDLING_TYPE}.getShootShellIndex 解码为空")
    by_ip = {ins.ip: idx for idx, ins in enumerate(code)}

    HANDLING_SYM = ("HANDLING",)
    HUNTER_SYM = ("HUNTER",)
    FLAG_GRP_SYM = ("FLAG_GRP",)

    def run_once(
        arrow_type: int,
        is_homing: int,
        charge_lv: int,
        flag_val: int,
    ) -> tuple[int | None, bool, bool, set[int]]:
        regs: dict[int, Any] = {
            Register.RDX: HANDLING_SYM,
            Register.R8: arrow_type,
            Register.R9: is_homing,
            Register.RSP: 0,
        }
        stack: dict[int, Any] = {}
        flags = {"zf": False, "cf": False, "sf": False, "of": False}
        read_charge = False
        read_homing = False
        queried_flags: set[int] = set()

        def set_cmp(a: int, b: int, bits: int = 32) -> None:
            mask = (1 << bits) - 1
            ua, ub = a & mask, b & mask
            res = (ua - ub) & mask
            sign = 1 << (bits - 1)
            sa = ua - (1 << bits) if ua & sign else ua
            sb = ub - (1 << bits) if ub & sign else ub
            sr = sa - sb
            flags["zf"] = res == 0
            flags["cf"] = ua < ub
            flags["sf"] = bool(res & sign)
            flags["of"] = sr < -(1 << (bits - 1)) or sr >= (1 << (bits - 1))

        def set_test(val: int, bits: int = 32) -> None:
            mask = (1 << bits) - 1
            uv = val & mask
            flags["zf"] = uv == 0
            flags["cf"] = False
            flags["sf"] = bool(uv & (1 << (bits - 1)))
            flags["of"] = False

        def cond_holds(m: int) -> bool | None:
            zf, cf, sf, of = flags["zf"], flags["cf"], flags["sf"], flags["of"]
            table = {
                Mnemonic.JE: zf,
                Mnemonic.JNE: not zf,
                Mnemonic.JA: (not cf) and (not zf),
                Mnemonic.JAE: not cf,
                Mnemonic.JB: cf,
                Mnemonic.JBE: cf or zf,
                Mnemonic.JG: (not zf) and (sf == of),
                Mnemonic.JGE: sf == of,
                Mnemonic.JL: sf != of,
                Mnemonic.JLE: zf or (sf != of),
                Mnemonic.JS: sf,
                Mnemonic.JNS: not sf,
                Mnemonic.CMOVE: zf,
                Mnemonic.CMOVNE: not zf,
                Mnemonic.CMOVA: (not cf) and (not zf),
                Mnemonic.CMOVAE: not cf,
                Mnemonic.CMOVB: cf,
                Mnemonic.CMOVBE: cf or zf,
                Mnemonic.CMOVG: (not zf) and (sf == of),
                Mnemonic.CMOVGE: sf == of,
                Mnemonic.CMOVL: sf != of,
                Mnemonic.CMOVLE: zf or (sf != of),
                Mnemonic.SETE: zf,
                Mnemonic.SETNE: not zf,
                Mnemonic.SETA: (not cf) and (not zf),
                Mnemonic.SETAE: not cf,
                Mnemonic.SETB: cf,
                Mnemonic.SETBE: cf or zf,
                Mnemonic.SETG: (not zf) and (sf == of),
                Mnemonic.SETGE: sf == of,
                Mnemonic.SETL: sf != of,
                Mnemonic.SETLE: zf or (sf != of),
            }
            return table.get(m)

        def is_32bit_reg(reg: int) -> bool:
            return reg in (
                Register.EAX,
                Register.EBX,
                Register.ECX,
                Register.EDX,
                Register.ESI,
                Register.EDI,
                Register.EBP,
                Register.ESP,
                Register.R8D,
                Register.R9D,
                Register.R10D,
                Register.R11D,
                Register.R12D,
                Register.R13D,
                Register.R14D,
                Register.R15D,
            )

        def read_reg_val(reg: int) -> Any:
            nonlocal read_homing
            fr = full_reg(reg=reg)
            if fr == Register.R9:
                read_homing = True
            v = regs.get(fr)
            if not isinstance(v, int):
                return v
            if reg in (
                Register.AL,
                Register.BL,
                Register.CL,
                Register.DL,
                Register.SIL,
                Register.DIL,
                Register.BPL,
                Register.SPL,
                Register.R8L,
                Register.R9L,
                Register.R10L,
                Register.R11L,
                Register.R12L,
                Register.R13L,
                Register.R14L,
                Register.R15L,
            ):
                return v & 0xFF
            if is_32bit_reg(reg=reg):
                return v & 0xFFFFFFFF
            return v

        def write_reg_val(reg: int, val: Any) -> None:
            fr = full_reg(reg=reg)
            if fr == Register.NONE:
                return
            if isinstance(val, int) and is_32bit_reg(reg=reg):
                val = val & 0xFFFFFFFF
            regs[fr] = val

        idx = 0
        steps = 0
        while 0 <= idx < len(code):
            if steps >= 500:
                raise ValueError(
                    f"{HANDLING_TYPE}.getShootShellIndex 超过 500 步，停在 {code[idx].ip:#x} "
                    f"(arrowType={arrow_type}, homing={is_homing}, charge={charge_lv}, flag={flag_val})"
                )
            steps += 1
            ins = code[idx]
            m = ins.mnemonic

            if ins.flow_control == FlowControl.RETURN:
                ret = regs.get(Register.RAX)
                if isinstance(ret, int):
                    signed = (
                        ret - 0x100000000 if (ret & 0x80000000) else (ret & 0xFFFFFFFF)
                    )
                    return (
                        (signed if signed >= 0 else None),
                        read_charge,
                        read_homing,
                        queried_flags,
                    )
                return None, read_charge, read_homing, queried_flags

            if ins.is_call_near:
                if ins.near_branch_target == flag_check_va:
                    fid = regs.get(Register.R8)
                    if (
                        boost_id is None
                        or fid != boost_id
                        or regs.get(Register.RDX) != FLAG_GRP_SYM
                    ):
                        raise ValueError(
                            f"getShootShellIndex 的增幅标志来源变化 {ins.ip:#x}"
                        )
                    queried_flags.add(fid)
                    for vr in _VOLATILE_REGS:
                        regs.pop(vr, None)
                    regs[Register.RAX] = flag_val
                    idx += 1
                    continue
                return None, read_charge, read_homing, queried_flags

            if ins.flow_control == FlowControl.UNCONDITIONAL_BRANCH:
                nxt = by_ip.get(ins.near_branch_target)
                if nxt is None:
                    break
                idx = nxt
                continue

            if ins.flow_control == FlowControl.INDIRECT_BRANCH:
                if ins.op_kind(0) == OpKind.REGISTER:
                    target_ip = regs.get(full_reg(reg=ins.op0_register))
                    if isinstance(target_ip, int) and target_ip in by_ip:
                        idx = by_ip[target_ip]
                        continue
                break

            if ins.flow_control == FlowControl.CONDITIONAL_BRANCH:
                c = cond_holds(m=m)
                if c is None:
                    break
                if c:
                    nxt = by_ip.get(ins.near_branch_target)
                    if nxt is None:
                        break
                    idx = nxt
                else:
                    idx += 1
                continue

            # Stack push/pop/sub/add RSP
            if m in (Mnemonic.PUSH, Mnemonic.POP):
                if m == Mnemonic.PUSH:
                    regs[Register.RSP] = regs.get(Register.RSP, 0) - 8
                    if ins.op_kind(0) == OpKind.REGISTER:
                        stack[regs[Register.RSP]] = regs.get(
                            full_reg(reg=ins.op0_register)
                        )
                else:
                    if ins.op_kind(0) == OpKind.REGISTER:
                        regs[full_reg(reg=ins.op0_register)] = stack.get(
                            regs.get(Register.RSP, 0)
                        )
                    regs[Register.RSP] = regs.get(Register.RSP, 0) + 8
                idx += 1
                continue

            if (
                m in (Mnemonic.SUB, Mnemonic.ADD)
                and ins.op_kind(0) == OpKind.REGISTER
                and full_reg(reg=ins.op0_register) == Register.RSP
            ):
                imm = immediate_operand(
                    insn=ins,
                    operand=1,
                )
                if imm is not None:
                    regs[Register.RSP] = (
                        regs.get(Register.RSP, 0) - imm
                        if m == Mnemonic.SUB
                        else regs.get(Register.RSP, 0) + imm
                    )
                idx += 1
                continue

            # LEA
            if m == Mnemonic.LEA and ins.op_kind(0) == OpKind.REGISTER:
                if ins.is_ip_rel_memory_operand:
                    write_reg_val(
                        reg=ins.op0_register,
                        val=ins.ip_rel_memory_address,
                    )
                else:
                    base_v = (
                        regs.get(full_reg(reg=ins.memory_base), 0)
                        if ins.memory_base != Register.NONE
                        else 0
                    )
                    idx_v = (
                        regs.get(full_reg(reg=ins.memory_index), 0)
                        if ins.memory_index != Register.NONE
                        else 0
                    )
                    if isinstance(base_v, int) and isinstance(idx_v, int):
                        disp = ins.memory_displacement
                        if disp >= 0x8000000000000000:
                            disp -= 1 << 64
                        val = base_v + idx_v * ins.memory_index_scale + disp
                        write_reg_val(
                            reg=ins.op0_register,
                            val=val,
                        )
                    else:
                        regs.pop(full_reg(reg=ins.op0_register), None)
                idx += 1
                continue

            # MOV / MOVZX / MOVSX / MOVSXD
            if m in (Mnemonic.MOV, Mnemonic.MOVZX, Mnemonic.MOVSX, Mnemonic.MOVSXD):
                if ins.op_kind(0) == OpKind.REGISTER:
                    imm = immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    if imm is not None:
                        write_reg_val(
                            reg=ins.op0_register,
                            val=imm,
                        )
                    elif ins.op_kind(1) == OpKind.REGISTER:
                        val = read_reg_val(reg=ins.op1_register)
                        if isinstance(val, int) and m == Mnemonic.MOVSXD:
                            val = (
                                val - 0x100000000
                                if (val & 0x80000000)
                                else (val & 0xFFFFFFFF)
                            )
                        write_reg_val(
                            reg=ins.op0_register,
                            val=val,
                        )
                    elif ins.op_kind(1) == OpKind.MEMORY:
                        base_r = full_reg(reg=ins.memory_base)
                        base_v = regs.get(base_r)
                        disp = ins.memory_displacement
                        if base_v == HANDLING_SYM and disp == charge_lv_off:
                            read_charge = True
                            write_reg_val(
                                reg=ins.op0_register,
                                val=charge_lv,
                            )
                        elif base_v == HANDLING_SYM and disp == hunter_off:
                            write_reg_val(
                                reg=ins.op0_register,
                                val=HUNTER_SYM,
                            )
                        elif base_v == HUNTER_SYM and disp == continue_flag_off:
                            write_reg_val(
                                reg=ins.op0_register,
                                val=FLAG_GRP_SYM,
                            )
                        elif base_r == Register.RSP:
                            write_reg_val(
                                reg=ins.op0_register,
                                val=stack.get(regs.get(Register.RSP, 0) + disp),
                            )
                        elif (
                            isinstance(base_v, int)
                            and ins.memory_index != Register.NONE
                        ):
                            idx_v = regs.get(full_reg(reg=ins.memory_index))
                            if isinstance(idx_v, int):
                                addr = base_v + idx_v * ins.memory_index_scale + disp
                                raw = read_rdata_bytes(
                                    image=image,
                                    address=addr,
                                    size=4,
                                )
                                if len(raw) == 4:
                                    signed_off = struct.unpack("<i", raw)[0]
                                    write_reg_val(
                                        reg=ins.op0_register,
                                        val=signed_off,
                                    )
                                else:
                                    regs.pop(full_reg(reg=ins.op0_register), None)
                            else:
                                regs.pop(full_reg(reg=ins.op0_register), None)
                        else:
                            regs.pop(full_reg(reg=ins.op0_register), None)
                    idx += 1
                    continue
                if (
                    ins.op_kind(0) == OpKind.MEMORY
                    and full_reg(reg=ins.memory_base) == Register.RSP
                ):
                    addr = regs.get(Register.RSP, 0) + ins.memory_displacement
                    if ins.op_kind(1) == OpKind.REGISTER:
                        stack[addr] = read_reg_val(reg=ins.op1_register)
                    else:
                        imm = immediate_operand(
                            insn=ins,
                            operand=1,
                        )
                        if imm is not None:
                            stack[addr] = imm
                    idx += 1
                    continue

            # CMOVcc / SETcc
            if m in (
                Mnemonic.CMOVE,
                Mnemonic.CMOVNE,
                Mnemonic.CMOVA,
                Mnemonic.CMOVAE,
                Mnemonic.CMOVB,
                Mnemonic.CMOVBE,
                Mnemonic.CMOVG,
                Mnemonic.CMOVGE,
                Mnemonic.CMOVL,
                Mnemonic.CMOVLE,
            ):
                if cond_holds(m=m):
                    if ins.op_kind(1) == OpKind.REGISTER:
                        write_reg_val(
                            reg=ins.op0_register,
                            val=read_reg_val(reg=ins.op1_register),
                        )
                idx += 1
                continue

            if m in (
                Mnemonic.SETE,
                Mnemonic.SETNE,
                Mnemonic.SETA,
                Mnemonic.SETAE,
                Mnemonic.SETB,
                Mnemonic.SETBE,
                Mnemonic.SETG,
                Mnemonic.SETGE,
                Mnemonic.SETL,
                Mnemonic.SETLE,
            ):
                c = cond_holds(m=m)
                if c is not None and ins.op_kind(0) == OpKind.REGISTER:
                    write_reg_val(
                        reg=ins.op0_register,
                        val=int(c),
                    )
                idx += 1
                continue

            # Arithmetic / Bitwise
            if (
                m == Mnemonic.XOR
                and ins.op_kind(0) == OpKind.REGISTER
                and ins.op_kind(1) == OpKind.REGISTER
            ):
                if full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register):
                    write_reg_val(
                        reg=ins.op0_register,
                        val=0,
                    )
                    set_test(val=0)
                    idx += 1
                    continue

            if m in (
                Mnemonic.ADD,
                Mnemonic.SUB,
                Mnemonic.OR,
                Mnemonic.AND,
                Mnemonic.SHL,
                Mnemonic.SHR,
            ):
                if ins.op_kind(0) == OpKind.REGISTER:
                    lhs = read_reg_val(reg=ins.op0_register)
                    rhs = (
                        read_reg_val(reg=ins.op1_register)
                        if ins.op_kind(1) == OpKind.REGISTER
                        else immediate_operand(
                            insn=ins,
                            operand=1,
                        )
                    )
                    if isinstance(lhs, int) and isinstance(rhs, int):
                        bits = 32 if is_32bit_reg(reg=ins.op0_register) else 64
                        if m == Mnemonic.ADD:
                            res = lhs + rhs
                        elif m == Mnemonic.SUB:
                            set_cmp(
                                a=lhs,
                                b=rhs,
                                bits=bits,
                            )
                            res = lhs - rhs
                        elif m == Mnemonic.OR:
                            res = lhs | rhs
                            set_test(
                                val=res,
                                bits=bits,
                            )
                        elif m == Mnemonic.AND:
                            res = lhs & rhs
                            set_test(
                                val=res,
                                bits=bits,
                            )
                        elif m == Mnemonic.SHL:
                            res = lhs << (rhs & 0x3F)
                        else:
                            res = (lhs & ((1 << bits) - 1)) >> (rhs & 0x3F)
                        write_reg_val(
                            reg=ins.op0_register,
                            val=res,
                        )
                    else:
                        regs.pop(full_reg(reg=ins.op0_register), None)
                    idx += 1
                    continue

            if m in (Mnemonic.INC, Mnemonic.DEC) and ins.op_kind(0) == OpKind.REGISTER:
                lhs = read_reg_val(reg=ins.op0_register)
                if isinstance(lhs, int):
                    bits = 32 if is_32bit_reg(reg=ins.op0_register) else 64
                    res = lhs + 1 if m == Mnemonic.INC else lhs - 1
                    set_test(
                        val=res,
                        bits=bits,
                    )
                    write_reg_val(
                        reg=ins.op0_register,
                        val=res,
                    )
                idx += 1
                continue

            if m == Mnemonic.CMP:
                lhs = None
                if ins.op_kind(0) == OpKind.REGISTER:
                    lhs = read_reg_val(reg=ins.op0_register)
                    bits = 32 if is_32bit_reg(reg=ins.op0_register) else 64
                elif (
                    ins.op_kind(0) == OpKind.MEMORY
                    and regs.get(full_reg(reg=ins.memory_base)) == HANDLING_SYM
                    and ins.memory_displacement == charge_lv_off
                ):
                    read_charge = True
                    lhs = charge_lv
                    bits = 32
                else:
                    bits = 32
                rhs = (
                    read_reg_val(reg=ins.op1_register)
                    if ins.op_kind(1) == OpKind.REGISTER
                    else immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                )
                if isinstance(lhs, int) and isinstance(rhs, int):
                    set_cmp(
                        a=lhs,
                        b=rhs,
                        bits=bits,
                    )
                idx += 1
                continue

            if m == Mnemonic.TEST:
                lhs = (
                    read_reg_val(reg=ins.op0_register)
                    if ins.op_kind(0) == OpKind.REGISTER
                    else None
                )
                rhs = (
                    read_reg_val(reg=ins.op1_register)
                    if ins.op_kind(1) == OpKind.REGISTER
                    else immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                )
                if isinstance(lhs, int) and isinstance(rhs, int):
                    bits = 32 if is_32bit_reg(reg=ins.op0_register) else 64
                    set_test(
                        val=lhs & rhs,
                        bits=bits,
                    )
                idx += 1
                continue

            idx += 1
        return None, read_charge, read_homing, queried_flags

    table: dict[int, list[_SelectorOutcome]] = {}
    for name, arrow_val in sorted(arrow_values.items(), key=lambda pair: pair[1]):
        if name in ("NONE", "MAX") or arrow_val < 0:
            continue
        # Evaluate across (is_homing in {0, 1}, charge_lv in charge_levels, flag_val in {0, 1}).
        samples: list[tuple[int, int, int, int, bool, bool, set[int]]] = []
        any_charge = False
        any_homing = False
        any_flags: set[int] = set()
        for homing in (0, 1):
            for lvl in charge_levels:
                for fv in (0, 1):
                    res, rc, rh, qf = run_once(
                        arrow_type=arrow_val,
                        is_homing=homing,
                        charge_lv=lvl,
                        flag_val=fv,
                    )
                    if res is not None:
                        samples.append((homing, lvl, fv, res, rc, rh, qf))
                        any_charge = any_charge or rc
                        any_homing = any_homing or rh
                        any_flags.update(qf)
        if not samples:
            continue

        # Check whether output actually depends on homing / charge_lv / flag_val.
        by_homing_flag: dict[tuple[int, int], set[int]] = defaultdict(set)
        for h, lvl, fv, res, _, _, _ in samples:
            by_homing_flag[(h, fv)].add(res)
        flag_matters = any(
            by_homing_flag.get((h, 0)) != by_homing_flag.get((h, 1)) for h in (0, 1)
        )
        homing_matters = any(
            by_homing_flag.get((0, fv)) != by_homing_flag.get((1, fv)) for fv in (0, 1)
        )

        outcomes: list[_SelectorOutcome] = []
        seen_out: set[_SelectorOutcome] = set()
        for fv in ((0, 1) if flag_matters else (0,)):
            for h in ((0, 1) if homing_matters else (0,)):
                lvl_results = {
                    lvl: res
                    for sh, lvl, sfv, res, _, _, _ in samples
                    if sh == h and sfv == fv
                }
                if not lvl_results:
                    continue
                unique_shells = set(lvl_results.values())
                if len(unique_shells) == 1:
                    only_shell = next(iter(unique_shells))
                    out = _SelectorOutcome(
                        shell_index=only_shell,
                        charge_level=None,
                        is_homing=bool(h) if homing_matters else None,
                        boost_active=bool(fv) if flag_matters else None,
                    )
                    if out not in seen_out:
                        seen_out.add(out)
                        outcomes.append(out)
                else:
                    for lvl, shell_idx in sorted(lvl_results.items()):
                        out = _SelectorOutcome(
                            shell_index=shell_idx,
                            charge_level=lvl,
                            is_homing=bool(h) if homing_matters else None,
                            boost_active=bool(fv) if flag_matters else None,
                        )
                        if out not in seen_out:
                            seen_out.add(out)
                            outcomes.append(out)
        if outcomes:
            table[arrow_val] = outcomes

    return table


# IL2CPP x64 calls pass the context and instance in RCX/RDX. The first
# stack argument follows the four Win64 register home slots.
_STACK_ARG = 4 * 8
_R = Register
_M = Mnemonic


def _op(ins: Instruction, mnemonic: int, *operands) -> bool:
    """Match registers and simple (base, displacement) operands exactly."""
    if ins.mnemonic != mnemonic or ins.op_count != len(operands):
        return False
    for n, operand in enumerate(operands):
        if operand is None:
            continue
        if isinstance(
            operand,
            tuple,
        ):
            base, disp = operand
            if (
                ins.op_kind(n) != OpKind.MEMORY
                or (disp is not None and ins.memory_displacement != disp)
                or ins.memory_index != Register.NONE
                or (base is not None and ins.memory_base != base)
            ):
                return False
        elif ins.op_kind(n) != OpKind.REGISTER or ins.op_register(n) != operand:
            return False
    return True


def _one(indices, *, source: str):
    matches = list(indices)
    if len(matches) != 1:
        raise ValueError(f"Wp11 {source} 应唯一，实际命中 {len(matches)} 项")
    return matches[0]


def _require(condition: bool, *, source: str) -> None:
    if not condition:
        raise ValueError(f"Wp11 原生分支或参数传递变化 {source}")


def _call(code, *, target: int) -> int:
    return _one(
        indices=(
            i
            for i, x in enumerate(code)
            if x.is_call_near and x.near_branch_target == target
        ),
        source=f"call {target:#x}",
    )


def _frame(code) -> int:
    # Include the return address, then follow the actual prologue.
    offset = 8
    for ins in code:
        if ins.mnemonic == _M.PUSH:
            offset += 8
        if _op(
            ins,
            _M.SUB,
            _R.RSP,
            None,
        ):
            return offset + immediate_operand(
                insn=ins,
                operand=1,
            )
    raise ValueError(f"Wp11 未识别栈帧 {code[0].ip:#x}")


def _src(code, *, before: int, reg: int) -> Instruction:
    """Find one reaching definition, following predecessors around early returns."""
    reg = full_reg(reg=reg)
    branches = defaultdict(list)
    for i, ins in enumerate(code):
        if ins.is_jcc_short_or_near or ins.is_jmp_short_or_near:
            branches[ins.near_branch_target].append(i)
    pending = [before]
    visited = set()
    sources = set()
    while pending:
        i = pending.pop()
        if i in visited:
            continue
        visited.add(i)
        incoming = branches[code[i].ip].copy()
        if i and code[i - 1].flow_control in (
            FlowControl.NEXT,
            FlowControl.CALL,
            FlowControl.INDIRECT_CALL,
            FlowControl.CONDITIONAL_BRANCH,
        ):
            incoming.append(i - 1)
        for j in incoming:
            ins = code[j]
            if (
                ins.flow_control in (FlowControl.CALL, FlowControl.INDIRECT_CALL)
                and reg in _VOLATILE_REGS
            ):
                raise ValueError(f"Wp11 寄存器跨调用失效 {ins.ip:#x}")
            if reg in written_full_regs(insn=ins):
                sources.add(j)
            else:
                pending.append(j)
    # Cold branches may reload the same stack argument at different IPs.
    if len(sources) > 1:
        first = code[min(sources)]
        if _op(
            first,
            _M.MOV,
            None,
            (_R.RSP, None),
        ) and all(
            _op(
                code[j],
                _M.MOV,
                first.op0_register,
                (_R.RSP, first.memory_displacement),
            )
            for j in sources
        ):
            return first
    return code[
        _one(
            indices=sources,
            source=f"{code[before].ip:#x} 的寄存器取值",
        )
    ]


def _arg_load(code, *, call: int, slot: int) -> Instruction:
    for i in reversed(range(call)):
        ins = code[i]
        if ins.flow_control in (FlowControl.CALL, FlowControl.INDIRECT_CALL):
            break
        if (
            ins.op0_kind == OpKind.MEMORY
            and ins.memory_base == _R.RSP
            and ins.memory_displacement == slot
        ):
            if ins.mnemonic == _M.MOV and ins.op1_kind == OpKind.REGISTER:
                return _src(
                    code=code,
                    before=i,
                    reg=ins.op1_register,
                )
            break
    raise ValueError(f"Wp11 箭种参数来源发生变化 {code[call].ip:#x}")


def _sequence(code, *pattern, source):
    """Locate a single contiguous data-flow sequence, without method offsets."""
    return _one(
        indices=(
            n
            for n in range(len(code) - len(pattern) + 1)
            if all(
                _op(
                    code[n + j],
                    *arguments,
                )
                for j, arguments in enumerate(pattern)
            )
        ),
        source=source,
    )


@dataclass
class _BowNative:
    records: dict[str, dict[str, Any]]
    cache: NativeCodeCache
    vtable_bias: int

    def field(self, owner, name, kind):
        return find_field_offset(
            records=self.records,
            type_name=owner,
            field_name=name,
            expected_type=kind,
        )

    def address(self, owner, name, **signature):
        return find_method_va(
            records=self.records,
            type_name=owner,
            method_name=name,
            **signature,
        )

    def code(self, owner, name, **signature):
        return self.cache.decode(
            address=self.address(
                owner=owner,
                name=name,
                **signature,
            )
        )

    def handling_cast(self):
        # Recover the type reference from a typed receiver, including dumps
        # where the RIP-relative type slot itself has not been initialized.
        code = self.code(
            owner=SHOT_BASE_TYPE,
            name="doEnter",
        )
        reset = _call(
            code=code,
            target=self.address(
                owner=HANDLING_TYPE,
                name="resetCharge",
            ),
        )
        pos = _one(
            indices=(
                i
                for i in range(
                    max(
                        0,
                        reset - 6,
                    ),
                    reset,
                )
                if code[i].mnemonic == _M.CMP
                and code[i].is_ip_rel_memory_operand
                and _op(
                    code[i + 1],
                    _M.CMOVE,
                    _R.RDX,
                    None,
                )
            ),
            source="cShotBase.doEnter → resetCharge",
        )
        return code[pos].ip_rel_memory_address

    def setting_branch(
        self, *, action_methods, arrow_off, setting_off, handling_cast, tsugiya, normal
    ):
        if arrow_off is None:
            return None
        found = []
        for method in action_methods:
            if method_stem(name=method.method_name) != "doEnter":
                continue
            code = self.cache.decode(address=method.function_address)
            for i, ins in enumerate(code):
                if (
                    _op(
                        ins,
                        _M.CMP,
                        (None, setting_off),
                        None,
                    )
                    and ins.memory_size == MemorySize.UINT8
                    and immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    == 0
                ):
                    found.append((code, i))
        if not found:
            return None
        _require(
            condition=len(found) == 1,
            source="doEnter.IsTsugiyaSetting",
        )
        ((code, i),) = found
        by_ip = {ins.ip: n for n, ins in enumerate(code)}

        def check_handling(pos, begin=0):
            base = code[pos].memory_base
            return any(
                x.mnemonic == _M.CMP
                and x.is_ip_rel_memory_operand
                and x.ip_rel_memory_address == handling_cast
                and code[j + 1].mnemonic in (_M.CMOVE, _M.CMOVNE)
                and code[j + 1].op0_register == base
                and not any(
                    base in written_full_regs(insn=y) and y.mnemonic != _M.XOR
                    for y in code[j + 2 : pos]
                )
                for j, x in enumerate(code[:pos])
                if j >= begin
            )

        branch = code[i + 1]
        _require(
            condition=check_handling(pos=i)
            and branch.mnemonic in (_M.JE, _M.JNE)
            and branch.near_branch_target in by_ip,
            source=f"IsTsugiyaSetting {code[i].ip:#x}",
        )
        armed, ordinary = i + 2, by_ip[branch.near_branch_target]
        if branch.mnemonic == _M.JNE:
            armed, ordinary = ordinary, armed

        def arrow_store(start, expected):
            for j in range(
                start,
                len(code),
            ):
                x = code[j]
                if x.flow_control != FlowControl.NEXT:
                    break
                if x.mnemonic != _M.MOV or x.op0_kind != OpKind.MEMORY:
                    continue
                shift = arrow_off - x.memory_displacement
                if shift not in (0, 4) or x.memory_size not in (
                    (MemorySize.UINT32, MemorySize.UINT64)
                    if not shift
                    else (MemorySize.UINT64,)
                ):
                    continue
                receiver = _src(
                    code=code,
                    before=i,
                    reg=x.memory_base,
                )
                if not _op(
                    receiver,
                    _M.MOV,
                    x.memory_base,
                    _R.RDX,
                ):
                    break
                value = x
                if x.op1_kind == OpKind.REGISTER:
                    value = _src(
                        code=code,
                        before=j,
                        reg=x.op1_register,
                    )
                imm = immediate_operand(
                    insn=value,
                    operand=1,
                )
                if (
                    value.mnemonic == _M.MOV
                    and imm is not None
                    and value.ip >= code[start].ip
                    and (imm >> (shift * 8)) & 0xFFFFFFFF == expected
                ):
                    return j
                break
            raise ValueError(f"Wp11 _ArrowType 分支写入变化 {code[start].ip:#x}")

        set_at = arrow_store(
            start=armed,
            expected=tsugiya,
        )
        normal_at = arrow_store(
            start=ordinary,
            expected=normal,
        )
        clear = _one(
            indices=(
                j
                for j, x in enumerate(code)
                if j > set_at
                and _op(
                    x,
                    _M.MOV,
                    (None, setting_off),
                    None,
                )
                and x.memory_size == MemorySize.UINT8
                and immediate_operand(
                    insn=x,
                    operand=1,
                )
                == 0
                and (
                    (
                        x.memory_base == code[i].memory_base
                        and not any(
                            x.memory_base in written_full_regs(insn=y)
                            for y in code[armed:j]
                        )
                    )
                    or check_handling(
                        pos=j,
                        begin=armed,
                    )
                )
            ),
            source=f"清除 IsTsugiyaSetting {code[set_at].ip:#x}",
        )
        _require(
            condition=not any(
                x.flow_control != FlowControl.NEXT
                and not (
                    x.mnemonic == _M.JE
                    and x.near_branch_target > code[clear].ip
                    and code[by_ip[x.near_branch_target] + 1].near_branch_target
                    == code[clear].ip
                )
                for x in code[set_at + 1 : clear]
            ),
            source="飞射箭清状态路径",
        )
        return {
            "doEnter": hex(code[0].ip),
            "settingRead": hex(code[i].ip),
            "armedStore": hex(code[set_at].ip),
            "ordinaryStore": hex(code[normal_at].ip),
            "settingClear": hex(code[clear].ip),
        }

    def verify_shot(
        self, *, action_methods, shot, arrow_off, arrow_slot, shoot_shell_va
    ):
        sender = shot.method
        code = self.cache.decode(address=sender.function_address)
        idx = _one(
            indices=(i for i, x in enumerate(code) if x.ip == shot.call_ip),
            source="发射点",
        )
        evidence = {}
        if method_stem(name=sender.method_name) == "shootShell":
            base = self.records[SHOT_BASE_TYPE]["methods"]
            slot = _one(
                indices=(
                    m["vtable_index"]
                    for k, m in base.items()
                    if method_stem(name=k) == "shootShell"
                    and [p["type"] for p in m["params"]]
                    == ["via.vec3", "via.vec3", ARROW_TYPE_ENUM]
                ),
                source="cShotBase.shootShell 虚函数",
            )
            override = self.records[sender.type_name]["methods"][sender.method_name]
            _require(
                condition=override["vtable_index"] == slot,
                source=f"{sender.type_name}.shootShell 虚函数槽",
            )
            load = _arg_load(
                code=code,
                call=idx,
                slot=arrow_slot,
            )
            _require(
                condition=_op(
                    load,
                    _M.MOV,
                    None,
                    (_R.RSP, _frame(code=code) + _STACK_ARG),
                ),
                source=sender.type_name,
            )
            if code[idx].near_branch_target != shoot_shell_va:
                base_shot = self.cache.decode(address=code[idx].near_branch_target)
                target = _call(
                    code=base_shot,
                    target=shoot_shell_va,
                )
                load = _arg_load(
                    code=base_shot,
                    call=target,
                    slot=arrow_slot,
                )
                _require(
                    condition=_op(
                        load,
                        _M.MOV,
                        None,
                        (_R.RSP, _frame(code=base_shot) + _STACK_ARG),
                    ),
                    source="cShotBase.shootShell 栈传参",
                )
                evidence["handlingCall"] = hex(base_shot[target].ip)
            update = self.code(
                owner=SHOT_BASE_TYPE,
                name="doUpdate",
            )
            _require(
                condition=any(
                    (x.is_call_near or x.is_jmp_short_or_near)
                    and x.near_branch_target == update[0].ip
                    for method in action_methods
                    if method_stem(name=method.method_name) == "doUpdate"
                    for x in self.cache.decode(address=method.function_address)
                ),
                source=f"{sender.type_name} → cShotBase.doUpdate",
            )

            # The two validated gun virtual calls locate slot zero for this
            # build. The receiver must own both the vtable and the arrow field.
            # iced_x86 compares instructions without their IPs. Identical
            # register moves can occur on different paths through doUpdate.
            by_ip = {ins.ip: i for i, ins in enumerate(update)}

            def dispatch_load(*, index: int) -> Instruction | None:
                target = update[index]
                if target.flow_control != FlowControl.INDIRECT_CALL:
                    return None
                before = index
                if target.op0_kind == OpKind.REGISTER:
                    # Some builds load the method pointer before setting up args.
                    target = _src(
                        code=update,
                        before=index,
                        reg=target.op0_register,
                    )
                    if target.mnemonic != _M.MOV or target.op1_kind != OpKind.MEMORY:
                        return None
                    before = by_ip[target.ip]
                elif target.op0_kind != OpKind.MEMORY:
                    return None
                if (
                    target.memory_index != _R.NONE
                    or target.memory_base == _R.NONE
                    or target.memory_displacement != self.vtable_bias + slot * 8
                ):
                    return None
                table = _src(
                    code=update,
                    before=before,
                    reg=target.memory_base,
                )
                receiver = _src(
                    code=update,
                    before=index,
                    reg=_R.RDX,
                )
                if not (
                    _op(
                        table,
                        _M.MOV,
                        target.memory_base,
                        (None, 0),
                    )
                    and _op(
                        receiver,
                        _M.MOV,
                        _R.RDX,
                        table.memory_base,
                    )
                ):
                    return None
                arrow = _arg_load(
                    code=update,
                    call=index,
                    slot=_STACK_ARG,
                )
                if not _op(
                    arrow,
                    _M.MOV,
                    None,
                    (table.memory_base, arrow_off),
                ):
                    return None
                first = min(by_ip[table.ip], by_ip[arrow.ip], by_ip[receiver.ip])
                if any(
                    table.memory_base in written_full_regs(insn=ins)
                    for ins in update[first:index]
                ):
                    return None
                return arrow

            code = update
            idx, load = _one(
                indices=(
                    (j, arrow)
                    for j in range(len(update))
                    if (arrow := dispatch_load(index=j)) is not None
                ),
                source="cShotBase.doUpdate → shootShell",
            )
            evidence["virtualCall"] = hex(code[idx].ip)
        else:
            _require(
                condition=method_stem(name=sender.method_name) == "doUpdate",
                source=sender.method_name,
            )
            load = _arg_load(
                code=code,
                call=idx,
                slot=arrow_slot,
            )
        _require(
            condition=_op(
                load,
                _M.MOV,
                None,
                (None, arrow_off),
            )
            and _op(
                _src(
                    code=code,
                    before=next(i for i, ins in enumerate(code) if ins.ip == load.ip),
                    reg=load.memory_base,
                ),
                _M.MOV,
                load.memory_base,
                _R.RDX,
            ),
            source=f"{sender.type_name}._ArrowType 取值",
        )
        return {**evidence, "arrowLoad": hex(load.ip)}

    def custom_child(self, *, component):
        signature = ["ace.cShellShootingInfoBase", CUSTOM_INDEX]
        create = self.address(
            owner=CHILD_COMP,
            name="createCustomChildShell",
            params=signature,
            returns="ace.ShellBase",
        )
        delete = self.code(
            owner=TSUGIYA_ATTACH_COMP,
            name="onForceDelete",
            params=[],
            returns="System.Void",
        )
        call = _call(
            code=delete,
            target=create,
        )
        ctor = _call(
            code=delete,
            target=self.address(
                owner="app.cShellShootingInfo",
                name=".ctor",
                params=[],
            ),
        )
        _require(
            condition=ctor < call
            and _op(
                delete[ctor - 3],
                _M.MOV,
                _R.RBX,
                _R.RAX,
            )
            and _op(
                delete[ctor - 1],
                _M.MOV,
                _R.RDX,
                _R.RAX,
            )
            and _op(
                delete[call - 4],
                _M.MOV,
                _R.RDX,
                (_R.RDI, component),
            )
            and _op(
                _src(
                    code=delete,
                    before=call,
                    reg=_R.RDI,
                ),
                _M.MOV,
                _R.RDI,
                _R.RDX,
            )
            and _op(
                delete[call - 2],
                _M.MOV,
                _R.R8,
                _R.RBX,
            )
            and _src(
                code=delete,
                before=call - 2,
                reg=_R.RBX,
            ).ip
            == delete[ctor - 3].ip,
            source="onForceDelete → createCustomChildShell",
        )
        arg = delete[call - 1]
        index = (
            0
            if _op(
                arg,
                _M.XOR,
                _R.R9D,
                _R.R9D,
            )
            else (
                immediate_operand(
                    insn=arg,
                    operand=1,
                )
                if _op(
                    arg,
                    _M.MOV,
                    _R.R9D,
                    None,
                )
                else None
            )
        )
        names = find_enum_names(
            records=self.records,
            enum_type=CUSTOM_INDEX,
        )
        _require(
            condition=index in names and names[index] != "MAX",
            source="自定义子弹体索引",
        )
        code = self.cache.decode(address=create)
        offset = self.field(
            owner=CUSTOM_PARAM,
            name="_ShellIndex",
            kind=CUSTOM_INDEX,
        )
        compare = _sequence(
            code,
            (_M.CMP, (None, offset), _R.EBP),
            (_M.JNE, None),
            source="_ShellIndex",
        )
        child = _call(
            code=code,
            target=self.address(
                owner=CHILD_COMP,
                name="createChildShell",
                returns="ace.ShellBase",
            ),
        )
        branch = compare + 2
        if code[branch].is_jmp_short_or_near:
            branch = _one(
                indices=(
                    i
                    for i, x in enumerate(code)
                    if x.ip == code[branch].near_branch_target
                ),
                source="_ShellIndex 匹配路径",
            )
        param = code[compare].memory_base
        _require(
            condition=_op(
                _src(
                    code=code,
                    before=compare,
                    reg=_R.RBP,
                ),
                _M.MOV,
                _R.EBP,
                _R.R9D,
            )
            and branch <= child
            and code[compare + 1].near_branch_target != code[branch].ip
            and all(
                x.flow_control in (FlowControl.NEXT, FlowControl.INDIRECT_CALL)
                for x in code[branch:child]
            )
            and (
                param == _R.R9
                or _op(
                    code[child - 1],
                    _M.MOV,
                    _R.R9,
                    param,
                )
            ),
            source="自定义子弹体参数 → createChildShell",
        )
        return {
            "onForceDelete": hex(delete[0].ip),
            "createCustomChildShell": hex(create),
            "call": hex(delete[call].ip),
            "indexCheck": hex(code[compare].ip),
            "createChildShellCall": hex(code[child].ip),
            "index": index,
            "indexName": names[index],
        }

    def charge_transfer(
        self, *, shoot_shell_va, selector_va, tsugiya, component, marked, value, attack
    ):
        shoot = self.cache.decode(address=shoot_shell_va)
        selector = _call(
            code=shoot,
            target=selector_va,
        )
        setup = self.code(
            owner=HANDLING_TYPE,
            name="setupShellArrow",
        )
        call = _call(
            code=shoot,
            target=setup[0].ip,
        )
        slot = _STACK_ARG + 8
        flag = _sequence(
            shoot,
            (_M.CMP, _R.EBX, None),
            (_M.SETE, (_R.RSP, slot)),
            source="shootShell → setupShellArrow 装设条件",
        )
        _require(
            condition=selector < flag < call
            and immediate_operand(
                insn=shoot[flag],
                operand=1,
            )
            == tsugiya
            and _op(
                shoot[selector - 2],
                _M.MOV,
                _R.R8D,
                _R.EBX,
            )
            and _op(
                shoot[call - 1],
                _M.MOV,
                _R.R9D,
                _R.EBX,
            )
            and _op(
                _src(
                    code=shoot,
                    before=selector,
                    reg=_R.RBX,
                ),
                _M.MOV,
                _R.EBX,
                (_R.RSP, _frame(code=shoot) + _STACK_ARG),
            ),
            source="shootShell → getShootShellIndex / setupShellArrow 箭种",
        )
        charge = self.field(
            owner=HANDLING_TYPE,
            name="<ChargeLv>k__BackingField",
            kind=CHARGE_LV_ENUM,
        )
        overwrite = self.field(
            owner=ARROW_COMP,
            name="_OverwriteArrowLv",
            kind=CHARGE_LV_ENUM,
        )
        write = _sequence(
            setup,
            (_M.MOV, _R.EAX, (None, charge)),
            (_M.VCVTSI2SS, _R.XMM0, None, _R.EAX),
            (_M.MOV, (_R.R15, overwrite), _R.EAX),
            source="装设蓄力等级",
        )
        branch = _one(
            indices=(
                i
                for i, b in enumerate(setup)
                if (
                    b.mnemonic == _M.JNE
                    and b.near_branch_target == setup[write].ip
                    or b.mnemonic == _M.JE
                    and i + 1 == write
                    and b.near_branch_target == setup[write + 9].ip
                )
                and _op(
                    setup[i - 1],
                    _M.TEST,
                    _R.R12L,
                    _R.R12L,
                )
            ),
            source="装设等级条件",
        )
        _require(
            condition=_op(
                _src(
                    code=setup,
                    before=branch - 1,
                    reg=_R.R12,
                ),
                _M.MOV,
                _R.R12L,
                (_R.RSP, _frame(code=setup) + slot),
            )
            and _op(
                setup[write + 5],
                _M.MOV,
                _R.RCX,
                (_R.R15, component),
            )
            and _op(
                setup[write + 6],
                _M.OR,
                _R.EAX,
                None,
            )
            and immediate_operand(
                insn=setup[write + 6],
                operand=1,
            )
            == 1
            and _op(
                setup[write + 7],
                _M.MOV,
                (_R.RCX, marked),
                _R.EAX,
            )
            and _op(
                setup[write + 8],
                _M.VMOVSS,
                (_R.RCX, value),
                _R.XMM0,
            ),
            source="ChargeLv → _MarkedValue",
        )
        passing = self.field(
            owner="ace.mcShellCallChildShellBase",
            name="_PassingInfo",
            kind="ace.cShellPassingInfoBase",
        )
        payload = self.field(
            owner=PASSING_INFO,
            name="<MarkedValue>k__BackingField",
            kind="System.Nullable`1<System.Single>",
        )
        transfer = self.code(
            owner=CHILD_COMP,
            name="createPassingInfo",
        )
        copy = _sequence(
            transfer,
            (_M.MOV, _R.RAX, (_R.R15, marked)),
            (_M.MOV, (_R.RDI, payload), _R.RAX),
            source="createPassingInfo.MarkedValue",
        )
        attach = self.code(
            owner=TSUGIYA_ATTACH_COMP,
            name="onSetup",
        )
        blast = self.code(
            owner=BLAST_COMP,
            name="onSetup",
        )
        level = self.field(
            owner=TSUGIYA_ATTACH_COMP,
            name="_ChargeLv",
            kind=CHARGE_LV_ENUM,
        )
        blast_rate = self.field(
            owner=BLAST_COMP,
            name="_AtkRate",
            kind="System.Single",
        )
        casts = []
        for code, receiver in ((attach, _R.R15), (blast, _R.RAX)):
            pos = _sequence(
                code,
                (_M.MOV, _R.RAX, (_R.RSI, component)),
                (_M.TEST, _R.RAX, _R.RAX),
                (_M.JE, None),
                (_M.MOV, receiver, (_R.RAX, passing)),
                (_M.TEST, receiver, receiver),
                (_M.JE, None),
                (_M.MOV, None, (receiver, 0)),
                (_M.MOV, None, (None, 0)),
                (_M.CMP, None, None),
                source="onSetup → _PassingInfo",
            )
            casts.append(code[pos + 8].ip_rel_memory_address)
        _require(
            condition=casts[0] == casts[1]
            and any(
                x.is_ip_rel_memory_operand and x.ip_rel_memory_address == casts[0]
                for x in transfer[:copy]
            ),
            source="传递信息类型",
        )
        unpack = ((_M.TEST, _R.AL, _R.AL), (_M.JE, None), (_M.SHR, _R.RAX, None))
        read = _sequence(
            attach,
            (_M.MOV, _R.RAX, (_R.R15, payload)),
            *unpack,
            (_M.VMOVD, _R.XMM0, _R.EAX),
            (_M.VCVTTSS2SI, _R.EAX, _R.XMM0),
            (_M.MOV, (_R.RSI, level), _R.EAX),
            source="附着体装设等级",
        )
        param = self.field(
            owner=ARROW_COMP,
            name="_ParamArrow",
            kind=ARROW_PARAM,
        )
        rates = self.field(
            owner=ARROW_PARAM,
            name="_TsugiyaAtkRate",
            kind="System.Single[]",
        )
        pos = _sequence(
            attach,
            (_M.VMOVSS, _R.XMM0, None),
            (_M.VMOVSS, (_R.RSI, attack), _R.XMM0),
            source="_TsugiyaAtkRate → _AtkRate",
        )
        access = attach[pos]
        array = access.memory_base
        # The Single[] payload follows the four-word RE Engine x64 array
        # header. Native code folds the one-based level adjustment into disp.
        table_load = _src(
            code=attach,
            before=pos,
            reg=array,
        )
        _require(
            condition=read < pos
            and access.memory_index_scale == 4
            and access.memory_displacement + 4 == 4 * 8
            and _op(
                _src(
                    code=attach,
                    before=pos,
                    reg=access.memory_index,
                ),
                _M.MOVSXD,
                access.memory_index,
                (_R.RSI, level),
            )
            and _op(
                table_load,
                _M.MOV,
                array,
                (array, rates),
            )
            and _op(
                _src(
                    code=attach,
                    before=next(
                        i for i, ins in enumerate(attach) if ins.ip == table_load.ip
                    ),
                    reg=array,
                ),
                _M.MOV,
                array,
                (_R.RSI, param),
            ),
            source="_TsugiyaAtkRate[ChargeLv - 1]",
        )
        apply = _sequence(
            blast,
            (_M.MOV, _R.RAX, (_R.RAX, payload)),
            *unpack,
            (_M.MOV, (_R.RSI, blast_rate), _R.EAX),
            source="爆炸体传递倍率",
        )
        getter = self.code(
            owner=BLAST_COMP,
            name="getExtraAttackRate",
            returns="System.Single",
        )
        _require(
            condition=immediate_operand(
                insn=attach[read + 3],
                operand=1,
            )
            == 32
            and immediate_operand(
                insn=blast[apply + 3],
                operand=1,
            )
            == 32
            and _op(
                getter[0],
                _M.VMOVSS,
                _R.XMM0,
                (_R.RDX, blast_rate),
            )
            and getter[1].mnemonic == _M.RET,
            source="爆炸体 getExtraAttackRate",
        )
        return {
            "setupShellArrow": hex(setup[0].ip),
            "chargeWrite": hex(setup[write + 8].ip),
            "createPassingInfo": hex(transfer[copy].ip),
            "attachCharge": hex(attach[read].ip),
            "baseRate": "_TsugiyaAtkRate[ChargeLv - 1]",
            "baseRateLoad": hex(access.ip),
            "blastMarkedValue": hex(blast[apply].ip),
            "getExtraAttackRate": hex(getter[0].ip),
        }

    def forced_hit(self, *, code, component, marked, value, attack):
        shell = self.field(
            owner="ace.mcShellBase",
            name="<Shell>k__BackingField",
            kind="ace.ShellBase",
        )
        timer = self.field(
            owner="ace.ShellBase",
            name="_LifeTimer",
            kind="ace.TIMER",
        )

        def timer_field(name):
            return timer + int(
                self.records["ace.TIMER"]["fields"][name]["offset_from_fieldptr"],
                16,
            )

        limit = timer_field(name="_Limit")
        elapsed = timer_field(name="_Timer")
        timeout = timer_field(name="_IsTimeOut")
        broken = self.field(
            owner=TSUGIYA_ATTACH_COMP,
            name="_IsBreak",
            kind="System.Boolean",
        )
        modifier = self.field(
            owner=TSUGIYA_ATTACH_COMP,
            name="_BreakRate",
            kind="System.Single",
        )
        _sequence(
            code,
            (_M.VMOVAPS, _R.XMM6, _R.XMM3),
            (_M.VMOVAPS, _R.XMM7, _R.XMM2),
            source="命中计时和倍率参数",
        )
        gate = _sequence(
            code,
            (_M.CMP, (_R.RBX, broken), None),
            (_M.JE, None),
            source="附着体 _IsBreak",
        )
        pos = _sequence(
            code,
            (_M.VMOVSS, _R.XMM0, (_R.RAX, limit)),
            (_M.VCVTSS2SD, _R.XMM1, _R.XMM0, _R.XMM0),
            (_M.VCVTSS2SD, _R.XMM2, _R.XMM7, _R.XMM7),
            (_M.VADDSD, _R.XMM1, _R.XMM2, _R.XMM1),
            (_M.VXORPD, _R.XMM2, _R.XMM2, _R.XMM2),
            (_M.VUCOMISD, _R.XMM1, _R.XMM2),
            (_M.JAE, None),
            source="附着体寿命加算",
        )
        neg = _sequence(
            code,
            (_M.MOV, (_R.RAX, limit), None),
            (_M.VMOVSS, _R.XMM0, (_R.RAX, elapsed)),
            (_M.VXORPD, _R.XMM1, _R.XMM1, _R.XMM1),
            (_M.VUCOMISS, _R.XMM0, _R.XMM1),
            (_M.SETAE, (_R.RAX, timeout)),
            (_M.VMOVSS, _R.XMM0, (_R.RSP, _frame(code=code) + _STACK_ARG)),
            (_M.VMOVSS, (_R.RBX, modifier), _R.XMM0),
            (_M.MOV, (_R.RBX, broken), None),
            (_M.JMP, None),
            source="寿命归零和破坏倍率",
        )
        positive = _sequence(
            code,
            (_M.VADDSS, _R.XMM0, _R.XMM0, _R.XMM7),
            (_M.VMOVSS, (_R.RAX, limit), _R.XMM0),
            (_M.VMOVSS, _R.XMM1, (_R.RAX, elapsed)),
            (_M.VUCOMISS, _R.XMM1, _R.XMM0),
            (_M.SETAE, (_R.RAX, timeout)),
            (_M.VMOVSS, _R.XMM0, (_R.RBX, modifier)),
            source="更新剩余寿命",
        )
        result = _sequence(
            code,
            (_M.VADDSS, _R.XMM1, _R.XMM6, (_R.RBX, attack)),
            (_M.VMOVSS, (_R.RBX, attack), _R.XMM1),
            (_M.MOV, _R.RAX, (_R.RBX, component)),
            (_M.VMULSS, _R.XMM0, _R.XMM1, _R.XMM0),
            (_M.MOV, _R.ECX, None),
            (_M.AND, _R.ECX, None),
            (_M.OR, _R.ECX, None),
            (_M.MOV, (_R.RAX, marked), _R.ECX),
            (_M.VMOVSS, (_R.RAX, value), _R.XMM0),
            source="命中加算和破坏倍率 → 子弹体",
        )
        _require(
            condition=_op(
                _src(
                    code=code,
                    before=gate,
                    reg=_R.RAX,
                ),
                _M.MOV,
                _R.RAX,
                (_R.RBX, shell),
            )
            and immediate_operand(
                insn=code[gate],
                operand=1,
            )
            == 0
            and code[gate + 1].near_branch_target == code[pos].ip
            and code[pos + 6].near_branch_target == code[positive].ip
            and pos + 7 == neg
            and immediate_operand(
                insn=code[neg],
                operand=1,
            )
            == 0
            and immediate_operand(
                insn=code[neg + 7],
                operand=1,
            )
            == 1
            and code[neg + 8].near_branch_target == code[result].ip
            and positive + 6 == result
            and immediate_operand(
                insn=code[result + 6],
                operand=1,
            )
            == 1,
            source="forcedHomingHit 分支汇合",
        )
        return {
            "forcedHomingHit": hex(code[0].ip),
            "limitCheck": hex(code[pos].ip),
            "timer": "!_IsBreak: _Limit = max(0, _Limit + _HitAddTimer), _IsTimeOut = _Timer >= _Limit",
            "breakWhen": "_Limit + _HitAddTimer < 0",
            "rateUpdate": "_AtkRate += _HitAddAtkRate",
            "markedValue": "_AtkRate * _BreakRate",
            "markedWrite": hex(code[result + 8].ip),
        }

    def hit_callers(self, *, code, forced, params, involve):
        arrow = self.field(
            owner=ARROW_COMP,
            name="<ArrowType>k__BackingField",
            kind=ARROW_TYPE_ENUM,
        )
        wp = self.field(
            owner=ARROW_COMP,
            name="_Wp11Param",
            kind=ACTION_PARAM,
        )
        info = TSUGIYA_ATTACH_COMP + ".cAttachInfo"
        target = self.field(
            owner=ARROW_COMP,
            name="<TsugiyaHomingTargetInfo>k__BackingField",
            kind=info,
        )
        attach = self.field(
            owner=info,
            name="Tsugiya",
            kind=TSUGIYA_ATTACH_COMP,
        )
        timer, add, modifier = (
            self.field(
                owner=HOMING_PARAM,
                name=name,
                kind="System.Single",
            )
            for name in ("_HitAddTimer", "_HitAddAtkRate", "_BreakRate")
        )
        hits = []
        for i, ins in enumerate(code):
            if not ins.is_call_near or ins.near_branch_target != forced:
                continue
            get = next(
                (
                    j
                    for j in reversed(range(i))
                    if code[j].is_call_near and code[j].near_branch_target == params
                ),
                None,
            )
            _require(
                condition=get is not None,
                source=f"getTsugiyaHitParam → {ins.ip:#x}",
            )
            owner = code[get - 3].memory_base
            param = _R.RBP if involve else _R.RAX
            rate = _R.XMM6 if involve else _R.XMM0
            args = i - 5 if involve else i - 4
            _require(
                condition=_op(
                    code[get - 3],
                    _M.MOV,
                    _R.RDX,
                    (owner, wp),
                )
                and _op(
                    code[get - 2],
                    _M.MOV,
                    _R.R8D,
                    (owner, arrow),
                )
                and _op(
                    code[args],
                    _M.VMOVSS,
                    _R.XMM2,
                    (param, timer),
                )
                and _op(
                    code[args + 1],
                    _M.VMOVSS,
                    _R.XMM3,
                    (param, add),
                )
                and _op(
                    code[args + 2],
                    _M.VMOVSS,
                    (_R.RSP, _STACK_ARG),
                    rate,
                ),
                source="getTsugiyaHitParam → forcedHomingHit",
            )
            if involve:
                _require(
                    condition=_op(
                        code[get + 1],
                        _M.MOV,
                        _R.RBP,
                        _R.RAX,
                    )
                    and any(
                        _op(
                            x,
                            _M.VMOVSS,
                            rate,
                            (reg, modifier),
                        )
                        for x in code[get + 2 : get + 6]
                        for reg in (_R.RAX, _R.RBP)
                    )
                    and code[args - 1].is_call_near
                    and _op(
                        code[i - 1],
                        _M.MOV,
                        _R.RDX,
                        _R.RAX,
                    ),
                    source="连带破坏倍率",
                )
            else:
                _require(
                    condition=get + 4 == args
                    and _op(
                        code[get + 1],
                        _M.VMOVSS,
                        rate,
                        (param, modifier),
                    )
                    and _op(
                        code[get + 2],
                        _M.MOV,
                        _R.RCX,
                        (owner, target),
                    )
                    and _op(
                        code[get + 3],
                        _M.MOV,
                        _R.RDX,
                        (_R.RCX, attach),
                    ),
                    source="追踪目标附着体",
                )
            hits.append(hex(ins.ip))
        _require(
            condition=bool(hits),
            source=f"{code[0].ip:#x} → forcedHomingHit",
        )
        return hits

    def detonation_chain(
        self, *, shoot_shell_va, selector_va, tsugiya, graph, charge_levels
    ):
        component = self.field(
            owner=ARROW_COMP,
            name="_CallChildShellComponent",
            kind=CHILD_COMP,
        )
        marked = self.field(
            owner=CHILD_COMP,
            name="_MarkedValue",
            kind="System.Nullable`1<System.Single>",
        )
        setter = self.code(
            owner=CHILD_COMP,
            name="setMarkedValue",
            params=["System.Single"],
        )
        pos = _sequence(
            setter,
            (_M.MOV, (_R.RDX, marked), _R.EAX),
            (_M.VMOVSS, (_R.RDX, None), _R.XMM2),
            source="setMarkedValue",
        )
        value = setter[pos + 1].memory_displacement
        forced = self.code(
            owner=TSUGIYA_ATTACH_COMP,
            name="forcedHomingHit",
            params=["System.Single"] * 3,
            returns="System.Boolean",
        )
        arrive = self.code(
            owner=ARROW_COMP,
            name="doUpdateHomingArrive",
            params=["System.Single"],
            returns="System.Boolean",
        )
        involve = self.code(
            owner=ARROW_COMP,
            name="updateInvolveBreakTsugiya",
            params=["System.Single"],
            returns="System.Boolean",
        )
        helpers = {
            int(
                detail["function"],
                16,
            )
            for name, detail in self.records[ARROW_COMP]["methods"].items()
            if name.startswith("<updateInvolveBreakTsugiya>g__involveBreakTsugiya|")
            and detail.get("function")
        }
        call = _one(
            indices=(
                x.near_branch_target
                for x in involve
                if x.is_call_near and x.near_branch_target in helpers
            ),
            source="updateInvolveBreakTsugiya 局部函数",
        )
        params = self.code(
            owner=ACTION_PARAM,
            name="getTsugiyaHitParam",
            params=[ARROW_TYPE_ENUM],
            returns=HOMING_PARAM,
        )
        path = "STM/GameDesign/Player/ActionData/Wp11/GlobalParam/Wp11GlobalActionParam.user.3.json"
        document = json.loads(
            (graph.natives_directory / path).read_text(encoding="utf-8")
        )
        (data,) = [row[ACTION_PARAM] for row in document if ACTION_PARAM in row]
        fields = {}
        for name, detail in self.records[ACTION_PARAM]["fields"].items():
            if detail["type"] != HOMING_PARAM:
                continue
            offset = self.field(
                owner=ACTION_PARAM,
                name=name,
                kind=HOMING_PARAM,
            )
            if any(
                _op(
                    x,
                    _M.MOV,
                    _R.RAX,
                    (_R.RDX, offset),
                )
                for x in params
            ):
                fields[name] = {
                    key: data[name][HOMING_PARAM][key]
                    for key in ("_HitAddTimer", "_HitAddAtkRate", "_BreakRate")
                }
        _require(
            condition=bool(fields),
            source="getTsugiyaHitParam 参数表",
        )
        attack = self.field(
            owner=TSUGIYA_ATTACH_COMP,
            name="_AtkRate",
            kind="System.Single",
        )
        proof = {
            **self.charge_transfer(
                shoot_shell_va=shoot_shell_va,
                selector_va=selector_va,
                tsugiya=tsugiya,
                component=component,
                marked=marked,
                value=value,
                attack=attack,
            ),
            **self.forced_hit(
                code=forced,
                component=component,
                marked=marked,
                value=value,
                attack=attack,
            ),
            "getTsugiyaHitParam": hex(params[0].ip),
            "parameterSource": path,
            "parameterFields": fields,
        }
        return {
            "chargeLevels": charge_levels,
            "homing_hit": {
                **proof,
                "doUpdateHomingArrive": hex(arrive[0].ip),
                "hitCalls": self.hit_callers(
                    code=arrive,
                    forced=forced[0].ip,
                    params=params[0].ip,
                    involve=False,
                ),
            },
            "involve_break": {
                **proof,
                "updateInvolveBreakTsugiya": hex(involve[0].ip),
                "helper": hex(call),
                "hitCalls": self.hit_callers(
                    code=self.cache.decode(address=call),
                    forced=forced[0].ip,
                    params=params[0].ip,
                    involve=True,
                ),
            },
            "force_delete": self.custom_child(
                component=component,
            ),
        }


def _extract_ctor_arrow_type_stores(
    *,
    code_cache: NativeCodeCache,
    ctors: list[Il2CppMethod],
    arrow_off: int | None,
    valid_values: set[int],
) -> set[int]:
    """Walk ctors base -> derived so a subclass ctor's _ArrowType write overrides its base."""
    if arrow_off is None:
        return set()
    current: set[int] = set()
    for ctor in ctors:
        written = _extract_arrow_type_stores(
            code_cache=code_cache,
            methods_to_scan=[ctor],
            arrow_off=arrow_off,
            valid_values=valid_values,
        )
        if written:
            current = written
    return current


def _extract_arrow_type_stores(
    *,
    code_cache: NativeCodeCache,
    methods_to_scan: list[Il2CppMethod],
    arrow_off: int | None,
    valid_values: set[int],
) -> set[int]:
    """Extract constant _ArrowType stores, including 32-bit AND packed 64-bit low/high stores."""
    if arrow_off is None:
        return set()
    found: set[int] = set()
    for m in methods_to_scan:
        code = code_cache.decode(
            address=m.function_address,
            max_bytes=4096,
        )
        const_regs: dict[int, int] = {}
        for ins in code:
            if ins.flow_control in (FlowControl.CALL, FlowControl.INDIRECT_CALL):
                for vr in _VOLATILE_REGS:
                    const_regs.pop(vr, None)
                continue
            if ins.flow_control != FlowControl.NEXT:
                # Preserve callee-saved zero/constant registers across local branches,
                # drop volatile registers at control-flow joins.
                for vr in _VOLATILE_REGS:
                    const_regs.pop(vr, None)
                continue
            if ins.mnemonic == Mnemonic.MOV and ins.op_kind(0) == OpKind.REGISTER:
                imm = immediate_operand(
                    insn=ins,
                    operand=1,
                )
                if imm is not None:
                    const_regs[full_reg(reg=ins.op0_register)] = imm
                elif (
                    ins.op_kind(1) == OpKind.REGISTER
                    and full_reg(reg=ins.op1_register) in const_regs
                ):
                    const_regs[full_reg(reg=ins.op0_register)] = const_regs[
                        full_reg(reg=ins.op1_register)
                    ]
                else:
                    const_regs.pop(full_reg(reg=ins.op0_register), None)
                continue
            if (
                ins.mnemonic == Mnemonic.XOR
                and ins.op_kind(0) == OpKind.REGISTER
                and ins.op_kind(1) == OpKind.REGISTER
                and full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register)
            ):
                const_regs[full_reg(reg=ins.op0_register)] = 0
                continue
            if ins.mnemonic == Mnemonic.MOV and ins.op_kind(0) == OpKind.MEMORY:
                disp = ins.memory_displacement
                val: int | None = None
                if ins.op_kind(1) == OpKind.REGISTER:
                    val = const_regs.get(full_reg(reg=ins.op1_register))
                else:
                    val = immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                if val is None:
                    continue
                # 32-bit or low-32 of 64-bit write at [reg + arrow_off]
                if disp == arrow_off:
                    lo = val & 0xFFFFFFFF
                    if lo in valid_values:
                        found.add(lo)
                # High-32 of packed 64-bit write at [reg + arrow_off - 4]
                # (including hi == 0 for ARROW_TYPE.NORMAL!)
                elif disp == arrow_off - 4 and (
                    ins.memory_size == MemorySize.UINT64 or val > 0xFFFFFFFF
                ):
                    hi = (val >> 32) & 0xFFFFFFFF
                    if hi in valid_values:
                        found.add(hi)
            else:
                for r in written_full_regs(insn=ins):
                    const_regs.pop(r, None)
    return found


def _extract_direct_shoot_shell_args(
    *,
    code: list[Instruction],
    call_ip: int,
    arrow_stack_disp: int | None,
    homing_stack_disp: int | None,
    arrow_off: int | None,
    field_arrow_values: set[int],
    valid_values: set[int],
) -> tuple[set[int], tuple[bool, ...]]:
    """Inspect stack argument stores feeding a direct cHunterWp11Handling.shootShell call."""
    call_idx = next((i for i, ins in enumerate(code) if ins.ip == call_ip), None)
    if call_idx is None:
        return set(), ()
    arrow_vals: set[int] = set()
    homing_vals: set[bool] = set()
    reg_vals: dict[int, Any] = {}

    start = max(0, call_idx - 40)
    for ins in code[start:call_idx]:
        if ins.flow_control in (FlowControl.CALL, FlowControl.INDIRECT_CALL):
            for vr in _VOLATILE_REGS:
                reg_vals.pop(vr, None)
            continue
        if (
            ins.mnemonic == Mnemonic.XOR
            and ins.op_kind(0) == OpKind.REGISTER
            and ins.op_kind(1) == OpKind.REGISTER
        ):
            if full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register):
                reg_vals[full_reg(reg=ins.op0_register)] = ("CONST", 0)
                continue
        if (
            ins.mnemonic in (Mnemonic.MOV, Mnemonic.MOVZX)
            and ins.op_kind(0) == OpKind.REGISTER
        ):
            imm = immediate_operand(
                insn=ins,
                operand=1,
            )
            if imm is not None:
                reg_vals[full_reg(reg=ins.op0_register)] = ("CONST", imm & 0xFFFFFFFF)
            elif ins.op_kind(1) == OpKind.REGISTER:
                reg_vals[full_reg(reg=ins.op0_register)] = reg_vals.get(
                    full_reg(reg=ins.op1_register)
                )
            elif (
                ins.op_kind(1) == OpKind.MEMORY
                and arrow_off is not None
                and ins.memory_displacement == arrow_off
            ):
                reg_vals[full_reg(reg=ins.op0_register)] = ("FIELD_ARROW",)
            else:
                reg_vals.pop(full_reg(reg=ins.op0_register), None)
            continue
        if (
            ins.mnemonic == Mnemonic.MOV
            and ins.op_kind(0) == OpKind.MEMORY
            and full_reg(reg=ins.memory_base) == Register.RSP
        ):
            disp = ins.memory_displacement
            src = (
                (
                    "CONST",
                    immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    & 0xFFFFFFFF,
                )
                if immediate_operand(
                    insn=ins,
                    operand=1,
                )
                is not None
                else (
                    reg_vals.get(full_reg(reg=ins.op1_register))
                    if ins.op_kind(1) == OpKind.REGISTER
                    else None
                )
            )
            if arrow_stack_disp is not None and disp == arrow_stack_disp:
                if (
                    isinstance(src, tuple)
                    and src[0] == "CONST"
                    and src[1] in valid_values
                ):
                    arrow_vals.add(src[1])
                elif src == ("FIELD_ARROW",):
                    arrow_vals.update(field_arrow_values)
            elif homing_stack_disp is not None and disp == homing_stack_disp:
                if isinstance(src, tuple) and src[0] == "CONST" and src[1] in (0, 1):
                    homing_vals.add(bool(src[1]))
            continue
        for r in written_full_regs(insn=ins):
            reg_vals.pop(r, None)

    return arrow_vals, tuple(sorted(homing_vals))
