"""Native Wp08 (Switch Axe) shell-trigger and delayed-blast tracer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import json
from typing import Any

from iced_x86 import Code, FlowControl, Instruction, Mnemonic, OpKind, Register

from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionSeed, Il2CppMethod
from .motion_catalogs import MotionTargetCatalog
from .motion_fields import ConstructorMotionScanner
from .motion_playback import _play, _this, refine_playback, set_motion_address
from .request_sets import RequestSetCatalog
from .track_colliders import WEAPON_TRACK, TrackColliderCatalog
from .pe import PeImage
from .shell_trigger_common import (
    NativeCodeCache,
    ShellGraph,
    find_enum_names,
    find_enum_values,
    find_field_offset,
    find_field_offset_in_lineage,
    find_method_va,
    find_method_vas,
    full_reg,
    immediate_operand,
    make_shell_condition,
    method_stem,
    resolve_action_methods,
    pe_rva,
    written_full_regs,
)

HANDLING_TYPE = "app.cHunterWp08Handling"
WEAPON_HANDLING_BASE = "app.cHunterWeaponHandlingBase"
HUNTER_TYPE = "app.HunterCharacter"
MODE_ENUM = "app.Wp08Def.MODE"
CONTINUE_FLAG_ENUM = "app.WeaponDef.CONTINUE_FLAG"
FLAG_GROUP_TYPE = "ace.cSafeContinueFlagGroup"
SHELL_COMPONENT_TYPE = "app.mcShellPlWp08"

EXTRA_TYPES_WP08: set[str] = {
    HANDLING_TYPE,
    WEAPON_HANDLING_BASE,
    HUNTER_TYPE,
    MODE_ENUM,
    CONTINUE_FLAG_ENUM,
    "app.Wp08Shell.FixedID",
    "app.Weapon",
    FLAG_GROUP_TYPE,
    SHELL_COMPONENT_TYPE,
    "app.cHunterActionBase",
    "app.cWpAttackActionBase",
    "app.cHunterBaseActionBase",
    "ace.cCharacterMotionSupporter",
    "app.Wp08Action.cSwordDischargeStabFinish",
    "app.Wp08Action.cSwordDischargeConstFinishBase",
    "ace.AceUtil.DIR4_FBLR",
}

_WP08_NAMESPACES = ("app.Wp08Action.", "app.Wp08SubAction.")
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


@dataclass(frozen=True, slots=True)
class _DelayHitBranch:
    shell_index: int
    call_ip: int
    required_flags: tuple[int, ...]
    excluded_flags: tuple[int, ...]
    mode: str | None
    requires: tuple[str, ...]
    excluded: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _FlagEmissionSite:
    flag_id: int
    method: Il2CppMethod
    call_ip: int
    is_axe_guard: bool | None  # False => proven SWORD, True => proven AXE


@dataclass(frozen=True, slots=True)
class _DirectBlastSite:
    helper_name: str
    helper_va: int
    method: Il2CppMethod
    call_ip: int
    shell_index: int
    phase: str | None
    requires: tuple[str, ...]
    arguments: dict[str, Any] | None = None


def scan_wp08(
    *,
    image: PeImage,
    code_cache: NativeCodeCache,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    actions: list[ActionSeed],
    graph: ShellGraph,
    motion_targets: MotionTargetCatalog,
    track_colliders: TrackColliderCatalog,
    request_sets: RequestSetCatalog,
) -> list[dict[str, Any]]:
    wp08_actions = [action for action in actions if action.scope == "Wp08"]
    if not wp08_actions:
        return []

    mode_values = find_enum_values(
        records=records,
        enum_type=MODE_ENUM,
    )
    mode_names = find_enum_names(
        records=records,
        enum_type=MODE_ENUM,
    )
    sword_mode = mode_values["SWORD"]
    axe_mode = mode_values["AXE"]
    flag_names = find_enum_names(
        records=records,
        enum_type=CONTINUE_FLAG_ENUM,
    )

    weapon_flag_off = find_field_offset(
        records=records,
        type_name=HUNTER_TYPE,
        field_name="_HunterWeaponFlag",
        expected_type=FLAG_GROUP_TYPE,
    )
    mode_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_Mode",
        expected_type=MODE_ENUM,
    )
    awake_timer_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_SwordAwakeTimer",
        expected_type="System.Single",
    )
    const_num_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_SwordAddConstShellNum",
        expected_type="System.Int32",
    )
    disable_add_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_IsDisableSwordAddHit",
        expected_type="System.Boolean",
        required=False,
    )
    boost_created_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_IsBoostSlashAddShellCreated",
        expected_type="System.Boolean",
        required=False,
    )
    switch_follow_created_off = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_IsSwitchFollowSlashAddShellCreated",
        expected_type="System.Boolean",
        required=False,
    )

    do_on_hit_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="doOnHit_AttackPost",
        returns="System.Void",
    )
    delay_shell_vas = {
        va
        for _, va in find_method_vas(
            records=records,
            type_name=HANDLING_TYPE,
            method_name="createDelayHitShell",
        )
    }
    if not delay_shell_vas:
        raise ValueError(f"{HANDLING_TYPE}.createDelayHitShell 未定位")
    flag_check_vas = {
        va
        for _, va in find_method_vas(
            records=records,
            type_name=FLAG_GROUP_TYPE,
            method_name="check",
            returns="System.Boolean",
        )
    }
    flag_on_vas = {
        va
        for _, va in find_method_vas(
            records=records,
            type_name=FLAG_GROUP_TYPE,
            method_name="on",
        )
    }
    if not flag_check_vas or not flag_on_vas:
        raise ValueError(f"{FLAG_GROUP_TYPE}.check/on 未定位")

    die_check_vas = {
        va
        for _, va in find_method_vas(
            records=records,
            type_name=HANDLING_TYPE,
            method_name="isAttackHitEnemyDie",
            returns="System.Boolean",
        )
    }
    change_mode_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="changeMode",
        params=[MODE_ENUM],
        returns="System.Void",
        required=False,
    )
    early_blast_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="beginBoostSlashShellBlast",
        params=[],
        returns="System.Void",
        required=False,
    )
    create_shell_va = find_method_va(
        records=records,
        type_name="app.Weapon",
        method_name="createShell",
        params=[
            "System.Int32",
            "app.cShellShootingInfo",
            "System.Action`1<ace.ShellBase>",
        ],
        returns="ace.ShellBase",
    )
    assert do_on_hit_va is not None
    assert weapon_flag_off is not None
    assert mode_off is not None
    assert awake_timer_off is not None
    assert const_num_off is not None
    assert create_shell_va is not None

    delay_branches = _analyze_do_on_hit_attack_post(
        code=code_cache.decode(
            address=do_on_hit_va,
            max_bytes=16384,
        ),
        delay_shell_vas=delay_shell_vas,
        flag_check_vas=flag_check_vas,
        die_check_vas=die_check_vas,
        mode_off=mode_off,
        mode_names=mode_names,
        awake_timer_off=awake_timer_off,
        const_num_off=const_num_off,
        disable_add_off=disable_add_off,
        boost_created_off=boost_created_off,
        switch_follow_created_off=switch_follow_created_off,
    )

    # Verify early-blast native helper if present in this build.
    early_blast_verified = _verify_early_blast_helper(
        code_cache=code_cache,
        records=records,
        early_blast_va=early_blast_va,
    )

    # Discover which Wp08 actions directly change mode, guard via _IsAxe,
    # emit CONTINUE_FLAGs, or call early_blast / direct discharge blast helpers.
    direct_modes: dict[str, set[int]] = defaultdict(set)
    guarded_actions: list[ActionSeed] = []
    flag_sites_by_action: dict[str, list[_FlagEmissionSite]] = defaultdict(list)
    early_blast_actions: set[str] = set()

    # Pre-scan direct blast helpers on cHunterWp08Handling.
    blast_helpers = _analyze_direct_blast_helpers(
        code_cache=code_cache,
        records=records,
        create_shell_va=create_shell_va,
    )
    direct_blast_sites: dict[str, list[_DirectBlastSite]] = defaultdict(list)

    for action in wp08_actions:
        cls_name = action.class_name
        action_methods = resolve_action_methods(
            methods=methods,
            action_class=cls_name,
            allowed_prefixes=_WP08_NAMESPACES,
        )

        is_axe_off = _verify_is_axe_field(
            image=image,
            code_cache=code_cache,
            methods=methods,
            records=records,
            action_class=cls_name,
            action_methods=action_methods,
            mode_off=mode_off,
            axe_mode=axe_mode,
        )

        if is_axe_off is not None:
            guarded_actions.append(action)
        for m in action_methods:
            code = code_cache.decode(
                address=m.function_address,
                max_bytes=8192,
            )
            if not code:
                continue
            stem = method_stem(name=m.method_name)

            # Record direct changeMode(SWORD/AXE) calls or inlined [handling + _Mode] = imm stores.
            # A later switch in doUpdate does not establish the mode on entry.
            if stem == "doEnter":
                for mode_val in _extract_change_mode_calls(
                    image=image,
                    records=records,
                    code=code,
                    change_mode_va=change_mode_va,
                    mode_off=mode_off,
                    valid_modes=(axe_mode, sword_mode),
                ):
                    direct_modes[cls_name].add(mode_val)

            # Record beginBoostSlashShellBlast callers.
            if early_blast_va is not None and any(
                ins.is_call_near and ins.near_branch_target == early_blast_va
                for ins in code
            ):
                early_blast_actions.add(cls_name)

            # Record _HunterWeaponFlag.on(flag_id) calls along CFG paths with _IsAxe state.
            sites = _extract_flag_on_sites(
                code=code,
                method=m,
                flag_on_vas=flag_on_vas,
                weapon_flag_off=weapon_flag_off,
                is_axe_off=is_axe_off,
            )
            flag_sites_by_action[cls_name].extend(sites)

            # Record direct discharge blast helper calls.
            if blast_helpers:
                direct_blast_sites[cls_name].extend(
                    _extract_direct_blast_calls(
                        image=image,
                        code_cache=code_cache,
                        methods=methods,
                        records=records,
                        action_class=cls_name,
                        action_methods=action_methods,
                        code=code,
                        method=m,
                        helpers=blast_helpers,
                    )
                )

    needed_flags = {
        flag
        for branch in delay_branches
        if branch.mode == "SWORD"
        for flag in branch.required_flags
    }
    candidates = {
        cls
        for cls, sites in flag_sites_by_action.items()
        if not direct_modes.get(cls)
        and any(
            site.flag_id in needed_flags and site.is_axe_guard is None for site in sites
        )
    }
    sword_only_groups, action_rcol_groups = _calibrate_wp08_rcol_groups(
        code_cache=code_cache,
        image=image,
        methods=methods,
        records=records,
        graph=graph,
        motion_targets=motion_targets,
        track_colliders=track_colliders,
        request_sets=request_sets,
        guarded_actions=guarded_actions,
        candidates=candidates,
    )

    output: list[dict[str, Any]] = []
    called_const_indices = {branch.shell_index for branch in delay_branches}
    called_blast_indices: set[int] = set()
    actions_by_class = {action.class_name: action for action in wp08_actions}

    # 1) Bind flag-gated doOnHit_AttackPost branches -> const -> lifespan/early_blast children.
    flag_gated_branches = [b for b in delay_branches if b.required_flags]
    for branch in flag_gated_branches:
        const_entry = graph.entry_by_index(
            source_scope="Wp08",
            entry_index=branch.shell_index,
        )
        if const_entry is None:
            raise ValueError(
                f"Wp08 doOnHit_AttackPost 引用了不存在的弹体下标 {branch.shell_index}"
            )
        const_info = graph.main_param_info(entry=const_entry)

        # Find all Wp08 actions that set ALL required_flags of this branch.
        matching_actions: list[tuple[ActionSeed, list[_FlagEmissionSite]]] = []
        for cls_name, sites in flag_sites_by_action.items():
            by_flag = defaultdict(list)
            for s in sites:
                by_flag[s.flag_id].append(s)
            if all(fid in by_flag for fid in branch.required_flags):
                relevant = [s for fid in branch.required_flags for s in by_flag[fid]]
                matching_actions.append((actions_by_class[cls_name], relevant))

        for action, sites in matching_actions:
            cls_name = action.class_name
            # Verify Sword-mode reachability when doOnHit_AttackPost requires SWORD.
            sword_proof = _verify_sword_reachability(
                action_class=cls_name,
                sites=sites,
                branch=branch,
                direct_modes=direct_modes,
                sword_mode=sword_mode,
                sword_only_groups=sword_only_groups,
                action_rcol_groups=action_rcol_groups,
            )
            if sword_proof is None:
                # Explicitly withhold unverified Axe-group / non-Sword actions
                # and report a diagnostic on each child blast entry.
                for link in const_info.child_links:
                    if link.trigger_kind == "lifespan":
                        child = graph.resolve_child_hash(
                            source_scope="Wp08",
                            child_hash=link.child_hash,
                            origin=f"Wp08[{const_entry.entry_index}]{const_entry.fixed_name}",
                        )
                        output.append(
                            dict(
                                reason=(
                                    f"wp08_flag_setter_lacks_sword_mode_proof:"
                                    f"{cls_name}"
                                ),
                                entry=child,
                                evidence={
                                    "actionClass": cls_name,
                                    "constEntryIndex": const_entry.entry_index,
                                    "constFixedName": const_entry.fixed_name,
                                    "requiredFlags": [
                                        flag_names.get(fid, str(fid))
                                        for fid in branch.required_flags
                                    ],
                                    **_group_evidence(
                                        groups=action_rcol_groups.get(cls_name, set()),
                                        sword_only_groups=sword_only_groups,
                                    ),
                                },
                            )
                        )
                continue

            confidence = (
                "derived"
                if sword_proof["kind"] == "calibrated_sword_rcol_group"
                else "proven"
            )
            base_evidence = {
                "handling": HANDLING_TYPE,
                "dispatcher": "doOnHit_AttackPost",
                "dispatcherAddress": hex(do_on_hit_va),
                "delayShellCall": hex(branch.call_ip),
                "constEntryIndex": const_entry.entry_index,
                "constFixedName": const_entry.fixed_name,
                "constMainParam": const_entry.main_param_path,
                "requiredFlags": [
                    {
                        "id": fid,
                        "name": flag_names.get(fid, str(fid)),
                    }
                    for fid in branch.required_flags
                ],
                "excludedFlags": [
                    {"id": fid, "name": flag_names.get(fid, str(fid))}
                    for fid in branch.excluded_flags
                ],
                "flagSites": [
                    {
                        "declaringType": s.method.type_name,
                        "method": s.method.method_name,
                        "call": hex(s.call_ip),
                        "flagId": s.flag_id,
                    }
                    for s in sites
                ],
                "modeProof": sword_proof,
            }
            requires = list(branch.requires)
            excluded = list(branch.excluded)

            # Expand lifespan & custom children of the const carrier.
            for link in const_info.child_links:
                child = graph.resolve_child_hash(
                    source_scope="Wp08",
                    child_hash=link.child_hash,
                    origin=f"Wp08[{const_entry.entry_index}]{const_entry.fixed_name}",
                )
                called_blast_indices.add(child.entry_index)
                if not graph.has_unique_attack_request_set(entry=child):
                    continue
                if link.trigger_kind == "lifespan":
                    cond = make_shell_condition(
                        trigger="lifespan",
                        mode=branch.mode,
                        phase="blast",
                        shell_type=child.fixed_name or None,
                        lifetime_seconds=const_info.life_sec,
                        requires=requires,
                        excluded=excluded,
                    )
                    output.append(
                        dict(
                            action=action,
                            entry=child,
                            confidence=confidence,
                            conditions=[cond],
                            evidence={
                                **base_evidence,
                                "childTrigger": "CallLifespanChildShell",
                                "childHash": link.child_hash,
                                "childEntryIndex": child.entry_index,
                                "childFixedName": child.fixed_name,
                            },
                        )
                    )
                elif link.trigger_kind == "custom":
                    if (
                        early_blast_verified
                        and cls_name in early_blast_actions
                        and link.custom_index == 0
                    ):
                        cond = make_shell_condition(
                            trigger="early_blast",
                            mode=branch.mode,
                            phase="blast",
                            shell_type=child.fixed_name or None,
                            requires=requires,
                            excluded=excluded,
                        )
                        output.append(
                            dict(
                                action=action,
                                entry=child,
                                confidence=confidence,
                                conditions=[cond],
                                evidence={
                                    **base_evidence,
                                    "childTrigger": "CallCustomChildShell",
                                    "customIndex": link.custom_index_name
                                    or str(link.custom_index),
                                    "customCaller": f"{HANDLING_TYPE}.beginBoostSlashShellBlast",
                                    "customCallerAddress": hex(early_blast_va or 0),
                                    "childHash": link.child_hash,
                                    "childEntryIndex": child.entry_index,
                                    "childFixedName": child.fixed_name,
                                },
                            )
                        )
                    else:
                        # Unverified custom child on Wp08 const carrier:
                        # Do NOT fabricate an emission; only report if no other
                        # path already covers this child from this action or if
                        # custom caller is genuinely missing.
                        if cls_name not in early_blast_actions and not any(
                            other.trigger_kind == "lifespan"
                            and other.child_hash == link.child_hash
                            for other in const_info.child_links
                        ):
                            output.append(
                                dict(
                                    reason=(
                                        f"wp08_custom_child_without_verified_caller:"
                                        f"{const_entry.fixed_name}"
                                    ),
                                    entry=child,
                                    evidence={
                                        **base_evidence,
                                        "customIndex": link.custom_index_name,
                                        "childHash": link.child_hash,
                                    },
                                )
                            )

    # 2) Direct discharge blast helpers (shootDischargeBlast / Aim / BattleRideFinish).
    for cls_name, sites in direct_blast_sites.items():
        action = actions_by_class[cls_name]
        for site in sites:
            entry = graph.entry_by_index(
                source_scope="Wp08",
                entry_index=site.shell_index,
            )
            if entry is None:
                raise ValueError(
                    f"Wp08 {site.helper_name} 引用了不存在的弹体下标 {site.shell_index}"
                )
            called_blast_indices.add(entry.entry_index)
            if not graph.has_unique_attack_request_set(entry=entry):
                continue
            cond = make_shell_condition(
                trigger="shoot",
                phase=site.phase,
                shell_type=entry.fixed_name or None,
                requires=site.requires,
            )
            output.append(
                dict(
                    action=action,
                    entry=entry,
                    conditions=[cond],
                    evidence={
                        "handling": HANDLING_TYPE,
                        "helperMethod": site.helper_name,
                        "helperAddress": hex(site.helper_va),
                        **(
                            {"arguments": site.arguments}
                            if site.arguments is not None
                            else {}
                        ),
                        "declaringType": site.method.type_name,
                        "actionMethod": site.method.method_name,
                        "call": hex(site.call_ip),
                        "entryIndex": entry.entry_index,
                        "fixedName": entry.fixed_name,
                    },
                )
            )

    # 3) Diagnostics for uncalled *_CONST -> attacking blast chains.
    for entry in graph.scope_entries(source_scope="Wp08"):
        if entry.entry_index in called_const_indices:
            continue
        if graph.has_unique_attack_request_set(entry=entry):
            continue
        info = graph.main_param_info(entry=entry)
        if not info.child_links:
            continue
        for link in info.child_links:
            if link.trigger_kind != "lifespan":
                continue
            child = graph.resolve_child_hash(
                source_scope="Wp08",
                child_hash=link.child_hash,
                origin=f"Wp08[{entry.entry_index}]{entry.fixed_name}",
            )
            if child.entry_index in called_blast_indices:
                continue
            if not graph.has_unique_attack_request_set(entry=child):
                continue
            output.append(
                dict(
                    reason=(
                        f"wp08_const_shell_has_no_native_caller:"
                        f"{entry.fixed_name}->{child.fixed_name}"
                    ),
                    entry=child,
                    evidence={
                        "constEntryIndex": entry.entry_index,
                        "constFixedName": entry.fixed_name,
                        "constMainParam": entry.main_param_path,
                        "childHash": link.child_hash,
                        "childEntryIndex": child.entry_index,
                        "childFixedName": child.fixed_name,
                        "lifetimeSeconds": info.life_sec,
                    },
                )
            )

    return output


def _analyze_do_on_hit_attack_post(
    *,
    code: list[Instruction],
    delay_shell_vas: set[int],
    flag_check_vas: set[int],
    die_check_vas: set[int],
    mode_off: int,
    mode_names: dict[int, str],
    awake_timer_off: int,
    const_num_off: int,
    disable_add_off: int | None,
    boost_created_off: int | None,
    switch_follow_created_off: int | None,
) -> list[_DelayHitBranch]:
    """CFG path-sensitive extraction of all createDelayHitShell sites in doOnHit_AttackPost."""
    if not code:
        return []
    by_ip = {ins.ip: idx for idx, ins in enumerate(code)}
    # Cleanup blocks merge unrelated predicates after the final emission.
    # Traverse only instructions that can still reach a createDelayHitShell call.
    predecessors: dict[int, list[int]] = defaultdict(list)
    pending = []
    for i, ins in enumerate(code):
        if ins.is_call_near and ins.near_branch_target in delay_shell_vas:
            pending.append(i)
        if ins.flow_control in (
            FlowControl.CONDITIONAL_BRANCH,
            FlowControl.UNCONDITIONAL_BRANCH,
        ):
            target = by_ip.get(ins.near_branch_target)
            if target is not None:
                predecessors[target].append(i)
        if ins.flow_control not in (
            FlowControl.RETURN,
            FlowControl.UNCONDITIONAL_BRANCH,
            FlowControl.INDIRECT_BRANCH,
        ):
            predecessors[i + 1].append(i)
    if not pending:
        raise ValueError(
            f"{HANDLING_TYPE}.doOnHit_AttackPost 未调用 createDelayHitShell"
        )
    reachable: set[int] = set()
    while pending:
        i = pending.pop()
        if i not in reachable:
            reachable.add(i)
            pending.extend(predecessors[i])

    # Each state is a compact symbolic predicate snapshot along a path from entry.
    # Handling pointer is RDX at entry (IL2CPP/RE Engine x64: RCX=context, RDX=this, R8=hitInfo, R9=isShell).
    # Track which registers hold: "HANDLING", "IS_SHELL", ("FLAG", flag_id), ("DIE_HIT",),
    # ("MODE",), ("AWAKE_POSITIVE",), ("CONST_NUM",), ("FIELD_BOOL", field_name), ("CONST", int).
    @dataclass(frozen=True, slots=True)
    class _State:
        regs: tuple[tuple[int, Any], ...]
        preds: tuple[tuple[str, Any], ...]
        last_cmp: Any

    def get_reg(state: _State, reg: int) -> Any:
        fr = full_reg(reg=reg)
        for k, v in state.regs:
            if k == fr:
                return v
        return None

    def set_reg(state: _State, reg: int, val: Any) -> _State:
        fr = full_reg(reg=reg)
        if fr == Register.NONE:
            return state
        items = [(k, v) for k, v in state.regs if k != fr]
        if val is not None:
            items.append((fr, val))
        items.sort(key=lambda pair: pair[0])
        return _State(
            regs=tuple(items),
            preds=state.preds,
            last_cmp=state.last_cmp,
        )

    def clear_volatile(state: _State, ret_val: Any = None) -> _State:
        items = [(k, v) for k, v in state.regs if k not in _VOLATILE_REGS]
        if ret_val is not None:
            items.append((Register.RAX, ret_val))
        items.sort(key=lambda pair: pair[0])
        return _State(
            regs=tuple(items),
            preds=state.preds,
            last_cmp=None,
        )

    def add_pred(state: _State, key: str, val: Any) -> _State:
        pair = (key, val)
        if pair in state.preds:
            return state
        return _State(
            regs=state.regs,
            preds=(*state.preds, pair),
            last_cmp=state.last_cmp,
        )

    init_regs = (
        (Register.RDX, ("HANDLING",)),
        (Register.R9, ("IS_SHELL",)),
    )
    start_state = _State(
        regs=init_regs,
        preds=(),
        last_cmp=None,
    )
    worklist: list[tuple[int, _State]] = [(0, start_state)]
    seen_at_ip: dict[int, set[tuple[tuple[str, Any], ...]]] = defaultdict(set)
    raw_hits: dict[tuple[int, int], list[tuple[tuple[str, Any], ...]]] = defaultdict(
        list
    )

    steps = 0
    while worklist:
        idx, st = worklist.pop()
        if idx not in reachable:
            continue
        # Bound path explosion by predicate signature at each join point.
        ip_seen = seen_at_ip[idx]
        if st.preds in ip_seen:
            continue
        if len(ip_seen) >= 48:
            raise ValueError(
                f"{HANDLING_TYPE}.doOnHit_AttackPost 在 {code[idx].ip:#x} 超过 48 个分支状态"
            )
        ip_seen.add(st.preds)

        while idx in reachable:
            if steps >= 80_000:
                raise ValueError(
                    f"{HANDLING_TYPE}.doOnHit_AttackPost 路径分析超过 80000 步，停在 {code[idx].ip:#x}"
                )
            steps += 1
            ins = code[idx]

            # Handle CALL
            if ins.is_call_near:
                target = ins.near_branch_target
                if target in delay_shell_vas:
                    arg = get_reg(
                        state=st,
                        reg=Register.R8,
                    )
                    if isinstance(arg, tuple) and arg[0] == "CONST":
                        raw_hits[(ins.ip, arg[1])].append(st.preds)
                    st = clear_volatile(
                        state=st,
                        ret_val=None,
                    )
                elif target in flag_check_vas:
                    arg = get_reg(
                        state=st,
                        reg=Register.R8,
                    )
                    if isinstance(arg, tuple) and arg[0] == "CONST":
                        st = clear_volatile(
                            state=st,
                            ret_val=("FLAG", arg[1]),
                        )
                    else:
                        st = clear_volatile(
                            state=st,
                            ret_val=None,
                        )
                elif target in die_check_vas:
                    st = clear_volatile(
                        state=st,
                        ret_val=("DIE_HIT",),
                    )
                else:
                    # Check if this is a motion phase / info getter (returns small int)
                    st = clear_volatile(
                        state=st,
                        ret_val=("CALL_RET", target),
                    )
                idx += 1
                continue
            if ins.flow_control == FlowControl.INDIRECT_CALL:
                st = clear_volatile(
                    state=st,
                    ret_val=("INDIRECT_RET", ins.ip),
                )
                idx += 1
                continue
            if ins.flow_control == FlowControl.RETURN:
                break
            if ins.flow_control == FlowControl.UNCONDITIONAL_BRANCH:
                nxt = by_ip.get(ins.near_branch_target)
                if nxt is not None:
                    worklist.append((nxt, st))
                break
            if ins.flow_control == FlowControl.CONDITIONAL_BRANCH:
                taken_ip = ins.near_branch_target
                taken_idx = by_ip.get(taken_ip)
                fall_idx = idx + 1 if idx + 1 < len(code) else None
                taken_pred, fall_pred = _branch_predicates(
                    mnemonic=ins.mnemonic,
                    cmp_info=st.last_cmp,
                )
                if taken_idx is not None:
                    nst = st
                    if taken_pred is not None:
                        nst = add_pred(
                            state=nst,
                            key=taken_pred[0],
                            val=taken_pred[1],
                        )
                    worklist.append((taken_idx, nst))
                if fall_idx is not None:
                    nst = st
                    if fall_pred is not None:
                        nst = add_pred(
                            state=nst,
                            key=fall_pred[0],
                            val=fall_pred[1],
                        )
                    worklist.append((fall_idx, nst))
                break
            if ins.flow_control == FlowControl.INDIRECT_BRANCH:
                break

            # Track comparisons & tests
            m = ins.mnemonic
            if m in (Mnemonic.TEST, Mnemonic.CMP):
                st = _State(
                    regs=st.regs,
                    preds=st.preds,
                    last_cmp=_decode_cmp(
                        ins=ins,
                        state=st,
                        get_reg=get_reg,
                        mode_off=mode_off,
                        const_num_off=const_num_off,
                        disable_add_off=disable_add_off,
                        boost_created_off=boost_created_off,
                        switch_follow_created_off=switch_follow_created_off,
                    ),
                )
                idx += 1
                continue
            if m in (
                Mnemonic.COMISS,
                Mnemonic.UCOMISS,
                Mnemonic.VCOMISS,
                Mnemonic.VUCOMISS,
            ):
                # Float comparison against _SwordAwakeTimer (either op0 or op1 is [handling + awake_timer_off])
                cmp_tag = None
                for op_i in (0, 1):
                    if ins.op_kind(op_i) == OpKind.MEMORY:
                        base_val = get_reg(
                            state=st,
                            reg=ins.memory_base,
                        )
                        if (
                            base_val == ("HANDLING",)
                            and ins.memory_displacement == awake_timer_off
                        ):
                            cmp_tag = ("AWAKE_TIMER_CMP", op_i)
                            break
                if cmp_tag is None:
                    # Also handle xmm register loaded earlier from [handling + awake_timer_off]
                    for op_i in (0, 1):
                        if ins.op_kind(op_i) == OpKind.REGISTER:
                            rv = get_reg(
                                state=st,
                                reg=ins.op_register(op_i),
                            )
                            if rv == ("AWAKE_TIMER",):
                                cmp_tag = ("AWAKE_TIMER_CMP", op_i)
                                break
                st = _State(
                    regs=st.regs,
                    preds=st.preds,
                    last_cmp=cmp_tag,
                )
                idx += 1
                continue

            # Track data movement into registers (including XMM for _SwordAwakeTimer)
            if m in (Mnemonic.MOVSS, Mnemonic.VMOVSS):
                if (
                    ins.op_kind(0) == OpKind.REGISTER
                    and ins.op_kind(1) == OpKind.MEMORY
                    and get_reg(
                        state=st,
                        reg=ins.memory_base,
                    )
                    == ("HANDLING",)
                    and ins.memory_displacement == awake_timer_off
                ):
                    st = set_reg(
                        state=st,
                        reg=ins.op0_register,
                        val=("AWAKE_TIMER",),
                    )
                    idx += 1
                    continue

            if (
                m == Mnemonic.XOR
                and ins.op_kind(0) == OpKind.REGISTER
                and ins.op_kind(1) == OpKind.REGISTER
            ):
                if full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register):
                    st = set_reg(
                        state=st,
                        reg=ins.op0_register,
                        val=("CONST", 0),
                    )
                    idx += 1
                    continue

            if m in (Mnemonic.MOV, Mnemonic.MOVZX, Mnemonic.MOVSX, Mnemonic.MOVSXD):
                if ins.op_kind(0) == OpKind.REGISTER:
                    imm = immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    if imm is not None:
                        st = set_reg(
                            state=st,
                            reg=ins.op0_register,
                            val=("CONST", imm & 0xFFFFFFFF),
                        )
                    elif ins.op_kind(1) == OpKind.REGISTER:
                        st = set_reg(
                            state=st,
                            reg=ins.op0_register,
                            val=get_reg(
                                state=st,
                                reg=ins.op1_register,
                            ),
                        )
                    elif ins.op_kind(1) == OpKind.MEMORY:
                        mem_tag = _classify_handling_mem(
                            ins=ins,
                            base_val=get_reg(
                                state=st,
                                reg=ins.memory_base,
                            ),
                            mode_off=mode_off,
                            const_num_off=const_num_off,
                            disable_add_off=disable_add_off,
                            boost_created_off=boost_created_off,
                            switch_follow_created_off=switch_follow_created_off,
                        )
                        st = set_reg(
                            state=st,
                            reg=ins.op0_register,
                            val=mem_tag,
                        )
                    else:
                        st = set_reg(
                            state=st,
                            reg=ins.op0_register,
                            val=None,
                        )
                    idx += 1
                    continue

            if (
                m
                in (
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
                )
                and ins.op_kind(0) == OpKind.REGISTER
                and ins.op_kind(1) == OpKind.REGISTER
            ):
                dst_val = get_reg(
                    state=st,
                    reg=ins.op0_register,
                )
                src_val = get_reg(
                    state=st,
                    reg=ins.op1_register,
                )
                if (
                    isinstance(dst_val, tuple)
                    and dst_val[0] == "CONST"
                    and isinstance(src_val, tuple)
                    and src_val[0] == "CONST"
                    and dst_val != src_val
                ):
                    worklist.append(
                        (
                            idx + 1,
                            set_reg(
                                state=st,
                                reg=ins.op0_register,
                                val=src_val,
                            ),
                        )
                    )
                    idx += 1
                    continue
                if isinstance(src_val, tuple) and src_val[0] == "CONST":
                    worklist.append(
                        (
                            idx + 1,
                            set_reg(
                                state=st,
                                reg=ins.op0_register,
                                val=src_val,
                            ),
                        )
                    )
                idx += 1
                continue

            if m == Mnemonic.LEA and ins.op_kind(0) == OpKind.REGISTER:
                base_val = get_reg(
                    state=st,
                    reg=ins.memory_base,
                )
                if (
                    isinstance(base_val, tuple)
                    and base_val[0] == "CONST"
                    and ins.memory_index == Register.NONE
                ):
                    st = set_reg(
                        state=st,
                        reg=ins.op0_register,
                        val=(
                            "CONST",
                            (base_val[1] + ins.memory_displacement) & 0xFFFFFFFF,
                        ),
                    )
                else:
                    st = set_reg(
                        state=st,
                        reg=ins.op0_register,
                        val=None,
                    )
                idx += 1
                continue

            # Invalidate any written GP registers we didn't specifically model.
            for reg in written_full_regs(insn=ins):
                if reg != Register.RSP:
                    st = set_reg(
                        state=st,
                        reg=reg,
                        val=None,
                    )
            if ins.rflags_modified and m not in (Mnemonic.MOV, Mnemonic.LEA):
                st = _State(
                    regs=st.regs,
                    preds=st.preds,
                    last_cmp=None,
                )
            idx += 1

    # Convert collected raw_hits into clean _DelayHitBranch records.
    branches: list[_DelayHitBranch] = []
    for (call_ip, shell_idx), pred_lists in sorted(raw_hits.items()):
        # Intersect predicates across all paths reaching the exact same call site,
        # Note: each createDelayHitShell call site corresponds to one distinct branch.
        common_preds = set(pred_lists[0])
        for pl in pred_lists[1:]:
            common_preds &= set(pl)
        # Preserve deterministic ordering from first path.
        ordered_preds = [p for p in pred_lists[0] if p in common_preds]

        req_flags: list[int] = []
        exc_flags: list[int] = []
        mode: str | None = None
        requires: list[str] = []
        excluded: list[str] = []

        for key, val in ordered_preds:
            if key == "IS_SHELL" and val is False:
                requires.append("melee_hit")
                excluded.append("shell_hit")
            elif key == "MODE":
                mode = mode_names.get(val)
            elif key == "FLAG_ON":
                req_flags.append(val)
            elif key == "FLAG_OFF":
                exc_flags.append(val)
            elif key == "AWAKE_ACTIVE" and val is True:
                requires.append("sword_awake_active")
            elif key == "CONST_NUM_EQ" and val == 0:
                requires.append("sword_add_const_shell_count_zero")
            elif key == "CONST_NUM_LT":
                requires.append("sword_add_const_shell_below_limit")
            elif key == "DISABLE_ADD_HIT" and val is False:
                excluded.append("disable_sword_add_hit")
            elif key == "BOOST_CREATED" and val is False:
                excluded.append("already_created_boost_slash_shell")
            elif key == "SWITCH_FOLLOW_CREATED" and val is False:
                excluded.append("already_created_switch_follow_shell")
            elif key == "DIE_HIT" and val is False:
                excluded.append("enemy_die_hit")

        branches.append(
            _DelayHitBranch(
                shell_index=shell_idx,
                call_ip=call_ip,
                required_flags=tuple(dict.fromkeys(req_flags)),
                excluded_flags=tuple(dict.fromkeys(exc_flags)),
                mode=mode,
                requires=tuple(dict.fromkeys(requires)),
                excluded=tuple(dict.fromkeys(excluded)),
            )
        )

    return branches


def _classify_handling_mem(
    ins: Instruction,
    base_val: Any,
    *,
    mode_off: int,
    const_num_off: int,
    disable_add_off: int | None,
    boost_created_off: int | None,
    switch_follow_created_off: int | None,
) -> Any:
    if base_val != ("HANDLING",):
        return None
    disp = ins.memory_displacement
    if disp == mode_off:
        return ("MODE",)
    if disp == const_num_off:
        return ("CONST_NUM",)
    if disable_add_off is not None and disp == disable_add_off:
        return ("DISABLE_ADD_HIT",)
    if boost_created_off is not None and disp == boost_created_off:
        return ("BOOST_CREATED",)
    if switch_follow_created_off is not None and disp == switch_follow_created_off:
        return ("SWITCH_FOLLOW_CREATED",)
    return None


def _decode_cmp(
    ins: Instruction,
    state: Any,
    *,
    get_reg: Any,
    mode_off: int,
    const_num_off: int,
    disable_add_off: int | None,
    boost_created_off: int | None,
    switch_follow_created_off: int | None,
) -> Any:
    m = ins.mnemonic
    lhs: Any = None
    if ins.op_kind(0) == OpKind.REGISTER:
        lhs = get_reg(state, ins.op0_register)
    elif ins.op_kind(0) == OpKind.MEMORY:
        lhs = _classify_handling_mem(
            ins=ins,
            base_val=get_reg(state, ins.memory_base),
            mode_off=mode_off,
            const_num_off=const_num_off,
            disable_add_off=disable_add_off,
            boost_created_off=boost_created_off,
            switch_follow_created_off=switch_follow_created_off,
        )
    if lhs is None:
        return None
    if m == Mnemonic.TEST:
        if ins.op_kind(1) == OpKind.REGISTER and full_reg(
            reg=ins.op0_register
        ) == full_reg(reg=ins.op1_register):
            return ("CMP_IMM", lhs, 0)
        imm = immediate_operand(
            insn=ins,
            operand=1,
        )
        if imm is not None:
            return ("CMP_IMM", lhs, 0)
        return None
    imm = immediate_operand(
        insn=ins,
        operand=1,
    )
    if imm is not None:
        return ("CMP_IMM", lhs, imm)
    return ("CMP_VAR", lhs)


def _branch_predicates(
    mnemonic: int, cmp_info: Any
) -> tuple[tuple[str, Any] | None, tuple[str, Any] | None]:
    if cmp_info is None:
        return None, None
    kind = cmp_info[0]
    if kind == "AWAKE_TIMER_CMP":
        op_index = cmp_info[1]
        # op0 = timer vs 0.0 -> JA/JAE/JG means timer > 0; JBE/JLE means timer <= 0.
        # op1 = 0.0 vs timer -> JB/JL means 0.0 < timer (active); JAE/JGE means 0.0 >= timer.
        if op_index == 0:
            if mnemonic in (Mnemonic.JA, Mnemonic.JG):
                return ("AWAKE_ACTIVE", True), ("AWAKE_ACTIVE", False)
            if mnemonic in (Mnemonic.JBE, Mnemonic.JLE):
                return ("AWAKE_ACTIVE", False), ("AWAKE_ACTIVE", True)
        else:
            if mnemonic in (Mnemonic.JB, Mnemonic.JL):
                return ("AWAKE_ACTIVE", True), ("AWAKE_ACTIVE", False)
            if mnemonic in (Mnemonic.JAE, Mnemonic.JGE):
                return ("AWAKE_ACTIVE", False), ("AWAKE_ACTIVE", True)
        return None, None

    if kind == "CMP_VAR":
        lhs = cmp_info[1]
        if lhs == ("CONST_NUM",):
            if mnemonic in (Mnemonic.JL, Mnemonic.JB):
                return ("CONST_NUM_LT", True), None
            if mnemonic in (Mnemonic.JGE, Mnemonic.JAE):
                return None, ("CONST_NUM_LT", True)
        return None, None

    if kind != "CMP_IMM":
        return None, None

    lhs, imm = cmp_info[1], cmp_info[2]
    is_je = mnemonic == Mnemonic.JE
    is_jne = mnemonic == Mnemonic.JNE
    if not (is_je or is_jne):
        if lhs == ("CONST_NUM",):
            if mnemonic in (Mnemonic.JL, Mnemonic.JB):
                return ("CONST_NUM_LT", True), None
            if mnemonic in (Mnemonic.JGE, Mnemonic.JAE):
                return None, ("CONST_NUM_LT", True)
        return None, None

    def eq_pred() -> tuple[str, Any] | None:
        if lhs == ("IS_SHELL",) and imm == 0:
            return ("IS_SHELL", False)
        if lhs == ("MODE",):
            return ("MODE", imm)
        if lhs == ("CONST_NUM",):
            return ("CONST_NUM_EQ", imm)
        if lhs[0] == "FLAG" and imm == 0:
            return ("FLAG_OFF", lhs[1])
        if (
            lhs[0]
            in ("DISABLE_ADD_HIT", "BOOST_CREATED", "SWITCH_FOLLOW_CREATED", "DIE_HIT")
            and imm == 0
        ):
            return (lhs[0], False)
        return None

    def ne_pred() -> tuple[str, Any] | None:
        if lhs == ("IS_SHELL",) and imm == 0:
            return ("IS_SHELL", True)
        if lhs[0] == "FLAG" and imm == 0:
            return ("FLAG_ON", lhs[1])
        if (
            lhs[0]
            in ("DISABLE_ADD_HIT", "BOOST_CREATED", "SWITCH_FOLLOW_CREATED", "DIE_HIT")
            and imm == 0
        ):
            return (lhs[0], True)
        return None

    if is_je:
        return eq_pred(), ne_pred()
    return ne_pred(), eq_pred()


def _verify_early_blast_helper(
    *,
    code_cache: NativeCodeCache,
    records: dict[str, dict[str, Any]],
    early_blast_va: int | None,
) -> bool:
    if early_blast_va is None:
        return False
    code = code_cache.decode(
        address=early_blast_va,
        max_bytes=2048,
    )
    if not code:
        return False
    # Verify beginBoostSlashShellBlast loads _BoostSlashConstShell, updates the
    # shell's remaining-life timer (or invokes a blast call), and clears the handle.
    shell_field = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_BoostSlashConstShell",
        required=False,
    )
    if shell_field is None:
        return False
    reads_const_shell = any(
        ins.op_count >= 2
        and ins.op_kind(1) == OpKind.MEMORY
        and ins.memory_displacement == shell_field
        for ins in code
    )
    writes_const_shell = any(
        ins.op_count >= 1
        and ins.op_kind(0) == OpKind.MEMORY
        and ins.memory_displacement == shell_field
        for ins in code
    )
    triggers_blast = any(
        ins.is_call_near
        or ins.flow_control == FlowControl.INDIRECT_CALL
        or (
            ins.mnemonic == Mnemonic.MOV
            and ins.op_kind(0) == OpKind.MEMORY
            and ins.memory_displacement != shell_field
            and immediate_operand(
                insn=ins,
                operand=1,
            )
            is not None
            and (
                immediate_operand(
                    insn=ins,
                    operand=1,
                )
                or 0
            )
            > 0
        )
        for ins in code
    )
    return reads_const_shell and (writes_const_shell or triggers_blast)


def _handling_cast(*, image, records, code, index):
    """Check the RIP-relative type used to select the receiver of a mode access."""
    base = code[index].memory_base
    for j in range(index - 1, 0, -1):
        move = code[j]
        if move.flow_control != FlowControl.NEXT:
            break
        if base not in written_full_regs(insn=move):
            continue
        check = code[j - 1]
        if not (
            move.mnemonic in (Mnemonic.CMOVE, Mnemonic.CMOVNE)
            and move.op0_register == base
            and check.mnemonic == Mnemonic.CMP
            and check.is_ip_rel_memory_operand
        ):
            return False
        ptr = image.read_function_bytes(
            virtual_address=check.ip_rel_memory_address,
            requested_length=8,
        )
        return len(ptr) == 8 and pe_rva(
            image=image,
            address=int.from_bytes(ptr, "little"),
        ) == pe_rva(
            image=image,
            address=int(records[HANDLING_TYPE]["address"], 16),
        )
    return False


def _verify_is_axe_field(
    *,
    image: PeImage,
    code_cache: NativeCodeCache,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    action_class: str,
    action_methods: list[Il2CppMethod],
    mode_off: int,
    axe_mode: int,
) -> int | None:
    off = find_field_offset_in_lineage(
        records=records,
        methods=methods,
        type_name=action_class,
        field_name="_IsAxe",
        expected_type="System.Boolean",
    )
    if off is None:
        return None
    for method in action_methods:
        if method_stem(name=method.method_name) != "doEnter":
            continue
        code = code_cache.decode(
            address=method.function_address,
            max_bytes=8192,
        )
        for index, store in enumerate(code):
            if (
                not index
                or store.code != Code.SETE_RM8
                or store.op0_kind != OpKind.MEMORY
            ):
                continue
            compare = code[index - 1]
            if (
                store.memory_displacement == off
                and store.memory_index == Register.NONE
                and compare.mnemonic == Mnemonic.CMP
                and compare.op0_kind == OpKind.MEMORY
                and compare.memory_displacement == mode_off
                and compare.memory_index == Register.NONE
                and immediate_operand(
                    insn=compare,
                    operand=1,
                )
                == axe_mode
                and _handling_cast(
                    image=image,
                    records=records,
                    code=code,
                    index=index - 1,
                )
                and _this(
                    image=image,
                    body={ins.ip: ins for ins in code},
                    register=store.memory_base,
                    before=store.ip,
                )
            ):
                return off
    raise ValueError(f"{action_class}._IsAxe 未核实为 _Mode == AXE")


def _extract_change_mode_calls(
    *,
    image: PeImage,
    records: dict[str, dict[str, Any]],
    code: list[Instruction],
    change_mode_va: int | None,
    mode_off: int,
    valid_modes: tuple[int, ...],
) -> list[int]:
    results: list[int] = []
    for idx, ins in enumerate(code):
        if (
            change_mode_va is not None
            and ins.is_call_near
            and ins.near_branch_target == change_mode_va
        ):
            # Look back in current basic block for R8D/R8 write.
            for j in range(idx - 1, max(-1, idx - 12), -1):
                prev = code[j]
                if prev.flow_control != FlowControl.NEXT:
                    break
                if Register.R8 not in written_full_regs(insn=prev):
                    continue
                if prev.mnemonic == Mnemonic.XOR and full_reg(
                    reg=prev.op0_register
                ) == full_reg(reg=prev.op1_register):
                    results.append(0)
                else:
                    imm = immediate_operand(
                        insn=prev,
                        operand=1,
                    )
                    if imm is not None:
                        results.append(imm & 0xFFFFFFFF)
                break
        elif (
            ins.mnemonic == Mnemonic.MOV
            and ins.op_kind(0) == OpKind.MEMORY
            and ins.memory_displacement == mode_off
            and ins.memory_index == Register.NONE
            and _handling_cast(
                image=image,
                records=records,
                code=code,
                index=idx,
            )
        ):
            # Inlined changeMode(mode): `mov dword ptr [handling + mode_off], imm`
            imm = immediate_operand(
                insn=ins,
                operand=1,
            )
            if imm is not None and (imm & 0xFFFFFFFF) in valid_modes:
                results.append(imm & 0xFFFFFFFF)
    return results


def _extract_flag_on_sites(
    *,
    code: list[Instruction],
    method: Il2CppMethod,
    flag_on_vas: set[int],
    weapon_flag_off: int,
    is_axe_off: int | None,
) -> list[_FlagEmissionSite]:
    """CFG walk collecting every _HunterWeaponFlag.on(flag_id) call with _IsAxe branch state."""
    if not code:
        return []
    if not any(
        ins.is_call_near and ins.near_branch_target in flag_on_vas for ins in code
    ):
        return []
    by_ip = {ins.ip: idx for idx, ins in enumerate(code)}

    # Track: regs holding ("THIS",), ("FLAG_GROUP",), ("IS_AXE",), ("CONST", int)
    # Plus path predicate `is_axe_state: bool | None`.
    worklist: list[tuple[int, tuple[tuple[int, Any], ...], bool | None, Any]] = [
        (0, ((Register.RDX, ("THIS",)),), None, None)
    ]
    visited: set[tuple[int, int | None, bool | None]] = set()
    found: dict[tuple[int, int, bool | None], _FlagEmissionSite] = {}

    def get_r(regs: tuple[tuple[int, Any], ...], r: int) -> Any:
        fr = full_reg(reg=r)
        for k, v in regs:
            if k == fr:
                return v
        return None

    def set_r(
        regs: tuple[tuple[int, Any], ...], r: int, v: Any
    ) -> tuple[tuple[int, Any], ...]:
        fr = full_reg(reg=r)
        if fr == Register.NONE:
            return regs
        items = [(k, val) for k, val in regs if k != fr]
        if v is not None:
            items.append((fr, v))
        items.sort(key=lambda p: p[0])
        return tuple(items)

    steps = 0
    while worklist:
        idx, regs, axe_state, last_cmp = worklist.pop()
        r8_val = get_r(
            regs=regs,
            r=Register.R8,
        )
        r8_const = (
            r8_val[1] if isinstance(r8_val, tuple) and r8_val[0] == "CONST" else None
        )
        visit_key = (idx, r8_const, axe_state)
        if visit_key in visited:
            continue
        visited.add(visit_key)

        while 0 <= idx < len(code):
            if steps >= 30_000:
                raise ValueError(
                    f"{method.type_name}.{method.method_name} 标志写入分析超过 30000 步，停在 {code[idx].ip:#x}"
                )
            steps += 1
            ins = code[idx]

            if ins.is_call_near:
                if ins.near_branch_target in flag_on_vas:
                    rdx_val = get_r(
                        regs=regs,
                        r=Register.RDX,
                    )
                    r8_v = get_r(
                        regs=regs,
                        r=Register.R8,
                    )
                    if (
                        rdx_val == ("FLAG_GROUP",)
                        and isinstance(r8_v, tuple)
                        and r8_v[0] == "CONST"
                    ):
                        fid = r8_v[1]
                        key = (ins.ip, fid, axe_state)
                        found.setdefault(
                            key,
                            _FlagEmissionSite(
                                flag_id=fid,
                                method=method,
                                call_ip=ins.ip,
                                is_axe_guard=axe_state,
                            ),
                        )
                regs = tuple((k, v) for k, v in regs if k not in _VOLATILE_REGS)
                last_cmp = None
                idx += 1
                continue

            if ins.flow_control == FlowControl.INDIRECT_CALL:
                regs = tuple((k, v) for k, v in regs if k not in _VOLATILE_REGS)
                last_cmp = None
                idx += 1
                continue
            if ins.flow_control == FlowControl.RETURN:
                break
            if ins.flow_control == FlowControl.UNCONDITIONAL_BRANCH:
                nxt = by_ip.get(ins.near_branch_target)
                if nxt is not None:
                    worklist.append((nxt, regs, axe_state, last_cmp))
                break
            if ins.flow_control == FlowControl.CONDITIONAL_BRANCH:
                taken_idx = by_ip.get(ins.near_branch_target)
                fall_idx = idx + 1 if idx + 1 < len(code) else None
                taken_axe = axe_state
                fall_axe = axe_state
                if last_cmp == ("IS_AXE_ZERO",):
                    if ins.mnemonic == Mnemonic.JE:
                        taken_axe, fall_axe = False, True
                    elif ins.mnemonic == Mnemonic.JNE:
                        taken_axe, fall_axe = True, False
                if taken_idx is not None:
                    worklist.append((taken_idx, regs, taken_axe, None))
                if fall_idx is not None:
                    worklist.append((fall_idx, regs, fall_axe, None))
                break
            if ins.flow_control == FlowControl.INDIRECT_BRANCH:
                break

            m = ins.mnemonic
            if m in (Mnemonic.CMP, Mnemonic.TEST) and is_axe_off is not None:
                is_axe_cmp = False
                if (
                    ins.op_kind(0) == OpKind.MEMORY
                    and ins.memory_displacement == is_axe_off
                    and get_r(
                        regs=regs,
                        r=ins.memory_base,
                    )
                    == ("THIS",)
                    and immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    == 0
                ):
                    is_axe_cmp = True
                elif (
                    ins.op_kind(0) == OpKind.REGISTER
                    and get_r(
                        regs=regs,
                        r=ins.op0_register,
                    )
                    == ("IS_AXE",)
                    and (
                        immediate_operand(
                            insn=ins,
                            operand=1,
                        )
                        == 0
                        or (
                            m == Mnemonic.TEST
                            and ins.op_kind(1) == OpKind.REGISTER
                            and full_reg(reg=ins.op0_register)
                            == full_reg(reg=ins.op1_register)
                        )
                    )
                ):
                    is_axe_cmp = True
                last_cmp = ("IS_AXE_ZERO",) if is_axe_cmp else None
                idx += 1
                continue

            if (
                m == Mnemonic.XOR
                and ins.op_kind(0) == OpKind.REGISTER
                and ins.op_kind(1) == OpKind.REGISTER
                and full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register)
            ):
                regs = set_r(
                    regs=regs,
                    r=ins.op0_register,
                    v=("CONST", 0),
                )
                last_cmp = None
                idx += 1
                continue

            if m in (Mnemonic.MOV, Mnemonic.MOVZX, Mnemonic.MOVSX, Mnemonic.MOVSXD):
                if ins.op_kind(0) == OpKind.REGISTER:
                    imm = immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    if imm is not None:
                        regs = set_r(
                            regs=regs,
                            r=ins.op0_register,
                            v=("CONST", imm & 0xFFFFFFFF),
                        )
                    elif ins.op_kind(1) == OpKind.REGISTER:
                        regs = set_r(
                            regs=regs,
                            r=ins.op0_register,
                            v=get_r(
                                regs=regs,
                                r=ins.op1_register,
                            ),
                        )
                    elif ins.op_kind(1) == OpKind.MEMORY:
                        disp = ins.memory_displacement
                        if disp == weapon_flag_off:
                            regs = set_r(
                                regs=regs,
                                r=ins.op0_register,
                                v=("FLAG_GROUP",),
                            )
                        elif (
                            is_axe_off is not None
                            and disp == is_axe_off
                            and get_r(
                                regs=regs,
                                r=ins.memory_base,
                            )
                            == ("THIS",)
                        ):
                            regs = set_r(
                                regs=regs,
                                r=ins.op0_register,
                                v=("IS_AXE",),
                            )
                        else:
                            regs = set_r(
                                regs=regs,
                                r=ins.op0_register,
                                v=None,
                            )
                    else:
                        regs = set_r(
                            regs=regs,
                            r=ins.op0_register,
                            v=None,
                        )
                    idx += 1
                    continue

            for reg in written_full_regs(insn=ins):
                if reg != Register.RSP:
                    regs = set_r(
                        regs=regs,
                        r=reg,
                        v=None,
                    )
            if ins.rflags_modified and m not in (Mnemonic.MOV, Mnemonic.LEA):
                last_cmp = None
            idx += 1

    return list(found.values())


_Group = tuple[str, int]


def _calibrate_wp08_rcol_groups(
    *,
    code_cache: NativeCodeCache,
    image: PeImage,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    graph: ShellGraph,
    motion_targets: MotionTargetCatalog,
    track_colliders: TrackColliderCatalog,
    request_sets: RequestSetCatalog,
    guarded_actions: list[ActionSeed],
    candidates: set[str],
) -> tuple[set[_Group], dict[str, set[_Group]]]:
    """Compare weapon tracks with both branches of a verified _Mode selector."""
    if not guarded_actions or not candidates:
        return set(), {}
    route = track_colliders.route(
        scope="Wp08",
        track_name=WEAPON_TRACK,
    )
    if route is None:
        raise ValueError("Wp08 缺少武器攻击轨道的 PFB 路由")
    docs = {}

    def groups(target) -> set[_Group]:
        found = set()
        for event in target.events:
            if event.track_name != WEAPON_TRACK:
                continue
            matches = {
                row.target_key: row
                for resource in route.rcols
                for row in request_sets.find_by_resource(
                    scope=target.scope,
                    rcol_resource_path=resource,
                    request_set_id=event.request_set_id,
                )
            }
            if len(matches) != 1:
                raise ValueError(
                    f"Wp08 武器轨道 {target.bank_id}/{target.motion_id} "
                    f"requestSetID={event.request_set_id} 匹配 {len(matches)} 个目标"
                )
            (record,) = matches.values()
            if record.rcol not in docs:
                path = (
                    graph.natives_directory
                    / "STM/GameDesign/Player/ActionData"
                    / record.rcol
                )
                docs[record.rcol] = json.loads(path.read_text(encoding="utf-8"))
            doc = docs[record.rcol]
            ordinal = record.source_request_set_ordinal
            rows = doc["requestSets"]
            label = f"{record.rcol} requestSets[{ordinal}]"
            if not 0 <= ordinal < len(rows):
                raise ValueError(f"{label} 超出源数组范围")
            row = rows[ordinal]
            if (row["requestSetID"], row["keyHash"]) != (
                record.request_set_id,
                record.key_hash,
            ):
                raise ValueError(f"{label} 与武器轨道 requestSet 标识不一致")
            group = row["groupIndex"]
            if type(group) is not int or not 0 <= group < len(doc["groupInfos"]):
                raise ValueError(f"{label} 碰撞组越界")
            found.add((record.rcol, group))
        return found

    scanner = ConstructorMotionScanner(
        image=image,
        methods=methods,
        targets=motion_targets,
        max_function_bytes=8192,
    )
    # Reuse the native mode comparison, arithmetic and setMotion verification.
    by_action = {action: [] for action in guarded_actions}
    refine_playback(
        image=image,
        methods=methods,
        records=records,
        actions=guarded_actions,
        scanner=scanner,
        hits_by_action=by_action,
    )
    modes = {"AXE": set(), "SWORD": set()}
    for hits in by_action.values():
        for hit in hits:
            mode = dict(hit.variant_evidence)["weaponMode"]
            modes[mode].update(groups(target=hit.target))
    if not modes["AXE"] or not modes["SWORD"]:
        return set(), {}

    # Only a field read from this instance that reaches the actual setMotion
    # call can establish the action's group. Include inherited doEnter.
    setter = set_motion_address(records=records)
    action_groups = {}
    for owner in sorted(candidates):
        ctors = [
            m
            for m in methods.target_methods.get(owner, ())
            if method_stem(name=m.method_name) == ".ctor"
        ]
        if len(ctors) != 1:
            continue
        fields = {
            dict(hit.field_evidence)["fieldOffset"]: hit.target
            for hit in scanner.scan(
                scope="Wp08",
                method=ctors[0],
            )
        }
        if not fields:
            continue
        entry = next(
            (
                m
                for cls in methods.lineage(type_name=owner)
                for m in methods.target_methods.get(cls, ())
                if method_stem(name=m.method_name) == "doEnter"
            ),
            None,
        )
        if entry is None:
            continue
        body = {
            i.ip: i
            for i in code_cache.decode(
                address=entry.function_address,
                max_bytes=8192,
            )
        }
        found = set()
        for i in body.values():
            offset = i.memory_displacement
            if not (
                offset in fields
                and i.memory_index == Register.NONE
                and i.mnemonic == Mnemonic.MOV
                and OpKind.MEMORY in (i.op0_kind, i.op1_kind)
                and _this(
                    image=image,
                    body=body,
                    register=i.memory_base,
                    before=i.ip,
                )
            ):
                continue
            if i.op0_kind == OpKind.MEMORY:
                del fields[offset]
            elif i.op0_register == Register.R8D and _play(
                body=body,
                value=i,
                setter=setter,
            ):
                found.update(groups(target=fields[offset]))
        if found:
            action_groups[owner] = found
    return modes["SWORD"] - modes["AXE"], action_groups


def _group_evidence(
    *, groups: set[_Group], sword_only_groups: set[_Group]
) -> dict[str, Any]:
    return {
        "actionRcolGroups": sorted({group for _, group in groups}),
        "swordOnlyRcolGroups": sorted({group for _, group in sword_only_groups}),
        "actionRcolResources": sorted({resource for resource, _ in groups}),
        "swordOnlyRcolResources": [
            {"rcol": resource, "groupIndex": group}
            for resource, group in sorted(sword_only_groups)
        ],
    }


def _verify_sword_reachability(
    *,
    action_class: str,
    sites: list[_FlagEmissionSite],
    branch: _DelayHitBranch,
    direct_modes: dict[str, set[int]],
    sword_mode: int,
    sword_only_groups: set[_Group],
    action_rcol_groups: dict[str, set[_Group]],
) -> dict[str, Any] | None:
    """Prefer native mode evidence. Only infer from the same weapon resource."""
    if branch.mode != "SWORD":
        return {"kind": "unrestricted_mode"}
    if not all(
        any(s.flag_id == fid and s.is_axe_guard is not True for s in sites)
        for fid in branch.required_flags
    ):
        return None
    if all(
        any(s.flag_id == fid and s.is_axe_guard is False for s in sites)
        for fid in branch.required_flags
    ):
        return {"kind": "native_is_axe_false_guard"}
    if direct_modes.get(action_class) == {sword_mode}:
        return {"kind": "native_change_mode_sword"}
    groups = action_rcol_groups.get(action_class, set())
    if groups and sword_only_groups and groups <= sword_only_groups:
        return {
            "kind": "calibrated_sword_rcol_group",
            **_group_evidence(
                groups=groups,
                sword_only_groups=sword_only_groups,
            ),
        }
    return None


def _analyze_direct_blast_helpers(
    *,
    code_cache: NativeCodeCache,
    records: dict[str, dict[str, Any]],
    create_shell_va: int,
) -> dict[int, tuple[str, list[tuple[int, str | None, tuple[str, ...]]]]]:
    """Decode shootDischargeBlast, shootDischargeAimBlast, shootBattleRideFinishBlast."""
    helpers: dict[int, tuple[str, list[tuple[int, str | None, tuple[str, ...]]]]] = {}

    # shootBattleRideFinishBlast(float) -> single literal createShell(r8d)
    ride_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="shootBattleRideFinishBlast",
        returns="System.Void",
        required=False,
    )
    if ride_va is not None:
        idxs = _extract_literal_create_shell_indices(
            code=code_cache.decode(
                address=ride_va,
                max_bytes=2048,
            ),
            create_shell_va=create_shell_va,
        )
        if len(idxs) == 1:
            helpers[ride_va] = (
                "shootBattleRideFinishBlast",
                [(idxs[0], "blast", ("riding_finish",))],
            )

    # 2) shootDischargeAimBlast(float) -> single literal createShell(r8d)
    aim_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="shootDischargeAimBlast",
        returns="System.Void",
        required=False,
    )
    if aim_va is not None:
        idxs = _extract_literal_create_shell_indices(
            code=code_cache.decode(
                address=aim_va,
                max_bytes=2048,
            ),
            create_shell_va=create_shell_va,
        )
        if len(idxs) == 1:
            helpers[aim_va] = (
                "shootDischargeAimBlast",
                [(idxs[0], "blast", ())],
            )

    # 3) shootDischargeBlast(bool isConst, bool isMax, float)
    blast_va = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="shootDischargeBlast",
        params=["System.Boolean", "System.Boolean", "System.Single"],
        returns="System.Void",
        required=False,
    )
    if blast_va is not None:
        code = code_cache.decode(
            address=blast_va,
            max_bytes=4096,
        )
        mapped = _eval_shoot_discharge_blast(
            code=code,
            create_shell_va=create_shell_va,
        )
        if mapped:
            helpers[blast_va] = ("shootDischargeBlast", mapped)

    return helpers


def _extract_literal_create_shell_indices(
    code: list[Instruction], create_shell_va: int
) -> list[int]:
    indices: list[int] = []
    for idx, ins in enumerate(code):
        if not (ins.is_call_near and ins.near_branch_target == create_shell_va):
            continue
        for j in range(idx - 1, max(-1, idx - 16), -1):
            prev = code[j]
            if prev.flow_control != FlowControl.NEXT:
                break
            if Register.R8 not in written_full_regs(insn=prev):
                continue
            if prev.mnemonic == Mnemonic.XOR and full_reg(
                reg=prev.op0_register
            ) == full_reg(reg=prev.op1_register):
                indices.append(0)
            else:
                imm = immediate_operand(
                    insn=prev,
                    operand=1,
                )
                if imm is not None:
                    indices.append(imm & 0xFFFFFFFF)
            break
    return list(dict.fromkeys(indices))


def _eval_shoot_discharge_blast(
    code: list[Instruction], create_shell_va: int
) -> list[tuple[int, str | None, tuple[str, ...]]]:
    """Evaluate shootDischargeBlast(r8b=isConst, r9b=isMax) for all 4 bool pairs."""
    if not code:
        return []
    by_ip = {ins.ip: idx for idx, ins in enumerate(code)}
    out: list[tuple[int, str | None, tuple[str, ...]]] = []

    for is_const in (0, 1):
        for is_max in (0, 1):
            regs: dict[int, int] = {Register.R8: is_const, Register.R9: is_max}
            zf: bool | None = None
            idx = 0
            seen = 0
            found_idx: int | None = None
            while 0 <= idx < len(code):
                if seen >= 400:
                    raise ValueError(
                        f"{HANDLING_TYPE}.shootDischargeBlast 超过 400 步，停在 {code[idx].ip:#x} "
                        f"(isConst={is_const}, isMax={is_max})"
                    )
                seen += 1
                ins = code[idx]
                if ins.is_call_near and ins.near_branch_target == create_shell_va:
                    found_idx = regs.get(Register.R8)
                    break
                if ins.flow_control == FlowControl.RETURN:
                    break
                if ins.flow_control == FlowControl.UNCONDITIONAL_BRANCH:
                    nxt = by_ip.get(ins.near_branch_target)
                    if nxt is None:
                        break
                    idx = nxt
                    continue
                if ins.flow_control == FlowControl.CONDITIONAL_BRANCH:
                    if zf is not None and ins.mnemonic in (Mnemonic.JE, Mnemonic.JNE):
                        take = zf if ins.mnemonic == Mnemonic.JE else (not zf)
                        if take:
                            nxt = by_ip.get(ins.near_branch_target)
                            if nxt is None:
                                break
                            idx = nxt
                            continue
                    idx += 1
                    continue

                m = ins.mnemonic
                if (
                    m == Mnemonic.TEST
                    and ins.op_kind(0) == OpKind.REGISTER
                    and ins.op_kind(1) == OpKind.REGISTER
                ):
                    if full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register):
                        v = regs.get(full_reg(reg=ins.op0_register))
                        zf = (v == 0) if v is not None else None
                    else:
                        zf = None
                    idx += 1
                    continue
                if m == Mnemonic.CMP and ins.op_kind(0) == OpKind.REGISTER:
                    v = regs.get(full_reg(reg=ins.op0_register))
                    imm = immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    zf = (v == imm) if (v is not None and imm is not None) else None
                    idx += 1
                    continue
                if (
                    m == Mnemonic.XOR
                    and ins.op_kind(0) == OpKind.REGISTER
                    and ins.op_kind(1) == OpKind.REGISTER
                ):
                    if full_reg(reg=ins.op0_register) == full_reg(reg=ins.op1_register):
                        regs[full_reg(reg=ins.op0_register)] = 0
                        zf = True
                        idx += 1
                        continue
                if (
                    m in (Mnemonic.MOV, Mnemonic.MOVZX)
                    and ins.op_kind(0) == OpKind.REGISTER
                ):
                    imm = immediate_operand(
                        insn=ins,
                        operand=1,
                    )
                    if imm is not None:
                        regs[full_reg(reg=ins.op0_register)] = imm & 0xFFFFFFFF
                    elif ins.op_kind(1) == OpKind.REGISTER:
                        sv = regs.get(full_reg(reg=ins.op1_register))
                        if sv is not None:
                            regs[full_reg(reg=ins.op0_register)] = sv
                        else:
                            regs.pop(full_reg(reg=ins.op0_register), None)
                    else:
                        regs.pop(full_reg(reg=ins.op0_register), None)
                    idx += 1
                    continue
                if (
                    m in (Mnemonic.CMOVE, Mnemonic.CMOVNE)
                    and ins.op_kind(0) == OpKind.REGISTER
                    and ins.op_kind(1) == OpKind.REGISTER
                ):
                    if zf is not None:
                        do_move = zf if m == Mnemonic.CMOVE else (not zf)
                        if do_move:
                            sv = regs.get(full_reg(reg=ins.op1_register))
                            if sv is not None:
                                regs[full_reg(reg=ins.op0_register)] = sv
                    idx += 1
                    continue
                if ins.is_call_near or ins.flow_control == FlowControl.INDIRECT_CALL:
                    for vr in _VOLATILE_REGS:
                        regs.pop(vr, None)
                    zf = None
                    idx += 1
                    continue
                for r in written_full_regs(insn=ins):
                    regs.pop(r, None)
                if ins.rflags_modified:
                    zf = None
                idx += 1

            if found_idx is not None:
                phase = "discharge_const" if is_const else "discharge_stand"
                req = ("discharge_max",) if is_max else ("discharge_normal",)
                out.append((found_idx, phase, req))
    return out


def _discharge_arguments(
    *,
    image: PeImage,
    code_cache: NativeCodeCache,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    action_class: str,
    action_methods: list[Il2CppMethod],
    code: list[Instruction],
    call_index: int,
) -> dict[str, Any]:
    """Resolve the two Boolean arguments at this particular shootDischargeBlast call."""
    label = f"{action_class}.shootDischargeBlast @ {code[call_index].ip:#x}"
    writes = {}
    for ins in reversed(code[:call_index]):
        if ins.flow_control != FlowControl.NEXT:
            break
        for reg in written_full_regs(insn=ins) & {Register.R8, Register.R9}:
            writes.setdefault(reg, ins)
        if len(writes) == 2:
            break
    phase = writes.get(Register.R8)
    charge = writes.get(Register.R9)
    if phase is None or charge is None:
        raise ValueError(f"{label} 缺少发射参数")
    if phase.mnemonic == Mnemonic.XOR and phase.op0_register == phase.op1_register:
        is_const = 0
    elif phase.mnemonic == Mnemonic.MOV:
        is_const = immediate_operand(
            insn=phase,
            operand=1,
        )
    else:
        is_const = None
    off = find_field_offset_in_lineage(
        records=records,
        methods=methods,
        type_name=action_class,
        field_name="_IsMaxCharge",
        expected_type="System.Boolean",
    )
    if not (
        is_const in (0, 1)
        and charge.mnemonic == Mnemonic.MOV
        and charge.op0_register == Register.R9L
        and charge.op1_kind == OpKind.MEMORY
        and charge.memory_index == Register.NONE
        and charge.memory_displacement == off
        and _this(
            image=image,
            body={i.ip: i for i in code},
            register=charge.memory_base,
            before=charge.ip,
        )
    ):
        raise ValueError(f"{label} 发射模式或 _IsMaxCharge 读取变化")

    def field_writes(body):
        for i in body.values():
            if (
                i.op0_kind == OpKind.MEMORY
                and i.memory_displacement == off
                and i.memory_index == Register.NONE
                and i.mnemonic == Mnemonic.MOV
                and _this(
                    image=image,
                    body=body,
                    register=i.memory_base,
                    before=i.ip,
                )
            ):
                yield i

    # Walk only constructors actually called with this instance. A subclass
    # store after the base call replaces its value before the shared reader.
    def initializer(ctor):
        body = {
            i.ip: i
            for i in code_cache.decode(
                address=ctor.function_address,
                max_bytes=8192,
            )
        }
        stores = {i.ip for i in field_writes(body=body)}
        value = None
        for i in body.values():
            if i.ip in stores:
                arg = immediate_operand(
                    insn=i,
                    operand=1,
                )
                if arg not in (0, 1) or i.op1_kind != OpKind.IMMEDIATE8:
                    raise ValueError(f"{label} _IsMaxCharge 构造写入变化")
                value = dict(
                    initializerType=ctor.type_name,
                    fieldWriteAddress=hex(i.ip),
                    isMax=bool(arg),
                )
            elif i.is_call_near:
                parent = methods.constructor_at(
                    caller_type=ctor.type_name,
                    address=i.near_branch_target,
                )
                if (
                    parent is not None
                    and parent.type_name != ctor.type_name
                    and parent.type_name.startswith(_WP08_NAMESPACES)
                    and _this(
                        image=image,
                        body=body,
                        register=Register.RDX,
                        before=i.ip,
                    )
                ):
                    value = initializer(ctor=parent)
        return value

    ctors = [m for m in action_methods if method_stem(name=m.method_name) == ".ctor"]
    resolved = initializer(ctor=ctors[0]) if len(ctors) == 1 else None
    if resolved is None:
        raise ValueError(f"{label} 缺少唯一的 _IsMaxCharge 构造值")
    for method in action_methods:
        if method_stem(name=method.method_name) == ".ctor":
            continue
        body = {
            i.ip: i
            for i in code_cache.decode(
                address=method.function_address,
                max_bytes=8192,
            )
        }
        if any(field_writes(body=body)):
            raise ValueError(f"{label} 构造后 _IsMaxCharge 仍被改写")
    return dict(
        isConst=bool(is_const),
        field="_IsMaxCharge",
        fieldOffset=off,
        fieldReadAddress=hex(charge.ip),
        **resolved,
    )


def _extract_direct_blast_calls(
    *,
    image: PeImage,
    code_cache: NativeCodeCache,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    action_class: str,
    action_methods: list[Il2CppMethod],
    code: list[Instruction],
    method: Il2CppMethod,
    helpers: dict[int, tuple[str, list[tuple[int, str | None, tuple[str, ...]]]]],
) -> list[_DirectBlastSite]:
    sites: list[_DirectBlastSite] = []
    for idx, ins in enumerate(code):
        if not ins.is_call_near or ins.near_branch_target not in helpers:
            continue
        helper_va = ins.near_branch_target
        helper_name, variants = helpers[helper_va]
        arguments = None
        if helper_name == "shootDischargeBlast":
            arguments = _discharge_arguments(
                image=image,
                code_cache=code_cache,
                methods=methods,
                records=records,
                action_class=action_class,
                action_methods=action_methods,
                code=code,
                call_index=idx,
            )
            phase = "discharge_const" if arguments["isConst"] else "discharge_stand"
            level = "discharge_max" if arguments["isMax"] else "discharge_normal"
            variants = [
                item for item in variants if item[1] == phase and level in item[2]
            ]
            if len(variants) != 1:
                raise ValueError(
                    f"{action_class} 无法唯一定位 {helper_name} 的 {phase}/{level} 分支"
                )
        for shell_idx, phase, req in variants:
            sites.append(
                _DirectBlastSite(
                    helper_name=helper_name,
                    helper_va=helper_va,
                    method=method,
                    call_ip=ins.ip,
                    shell_index=shell_idx,
                    phase=phase,
                    requires=req,
                    arguments=arguments,
                )
            )
    return sites
