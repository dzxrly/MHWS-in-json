"""Reviewed shared Combat callbacks and asynchronous BTable request boundaries.

The event tables describe the shared native owner. Their dispatch destinations
come only from this monster's inventory and a separately verified dispatcher.
The manager routes events before the Combat callbacks run. Resource selection
uses the monster's own ParamPack, with live readiness checks kept separate.
"""

import json
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
from ..config import (
    COMBAT_FIELDS as FIELDS,
    COMBAT_HELPER_METHODS as HELPER_METHODS,
    COMBAT_METHODS,
    COMBAT_MINICOMPONENTS,
    COMBAT_NATIVE_TARGETS as NATIVE_TARGETS,
    COMBAT_STATE_SIGN_COMPONENT_WRITES,
    COMBAT_STATE_SIGN_COMPONENTS,
    EVIDENCE_DIR,
)
from .expressions import combined, compare, runtime
from ..native.symbols import method_stem
from ..resources.reader import typed

RETRY_SLOT = "DEPLETION_RETRY_CHARGE"
RETRY_FLAG = "context:Conditions.Depletion._EnableRetry"


@lru_cache(maxsize=1)
def receipt():
    return json.loads(
        Path(EVIDENCE_DIR / "combat_entry_evidence.v1.json").read_text(encoding="utf-8")
    )


def _suffixed_methods():
    """Map COMBAT_METHODS stems to this version's suffixed evidence keys."""
    keys = {}
    for key, row in receipt()["methods"].items():
        keys.setdefault((row["type"], method_stem(key)), []).append(key)
    result = {}
    for role, identity in COMBAT_METHODS.items():
        if len(keys.get(identity, [])) != 1:
            raise ValueError(
                "共享 Combat 证据中的方法无法唯一对应：" + ".".join(identity)
            )
        result[role] = keys[identity][0]
    return result


def _verify_references(metadata, pe):
    """Re-read data that a relocation-normalized method digest cannot cover."""
    from capstone import CS_ARCH_X86, CS_MODE_64, CS_OP_IMM, CS_OP_MEM, Cs

    proof = receipt()
    rows = {role: proof["methods"][name] for role, name in _suffixed_methods().items()}
    decoder = Cs(
        arch=CS_ARCH_X86,
        mode=CS_MODE_64,
    )
    decoder.detail = True

    def target(role, offset, *, direct=False):
        row = rows[role]
        location = f"{row['type']}.{row['method']}+{offset:#x}"
        address = (
            int(
                row["address"],
                base=16,
            )
            + offset
        )
        size = min(
            15,
            int(
                row["end"],
                base=16,
            )
            - address,
        )
        ins = next(
            decoder.disasm(
                code=pe.read(
                    address=address,
                    size=size,
                ),
                offset=address,
                count=1,
            ),
            None,
        )
        if ins:
            if direct and ins.mnemonic == "call" and ins.operands[0].type == CS_OP_IMM:
                return ins.operands[0].imm, location
            if not direct:
                for op in ins.operands:
                    if (
                        op.type == CS_OP_MEM
                        and ins.reg_name(reg_id=op.mem.base) == "rip"
                    ):
                        return ins.address + ins.size + op.mem.disp, location
        raise ValueError("共享 Combat 引用指令变化：" + location)

    def read_uint(address, site, size=8):
        raw = pe.read(
            address=address,
            size=size,
        )
        if len(raw) != size:
            raise ValueError(f"共享 Combat 方法或类型描述符缺失：{site} → {address:#x}")
        return int.from_bytes(
            bytes=raw,
            byteorder="little",
        )

    # The two short, position-independent helpers have no IL2CPP names.
    # Follow every reviewed call and require a single target and the same body.
    for check in proof["nativeCalls"]:
        expected = bytes.fromhex(check["body"])
        first = None
        for role, offsets in check["uses"].items():
            for offset in offsets:
                address, site = target(
                    role=role,
                    offset=offset,
                    direct=True,
                )
                if (
                    (first is not None and first != address)
                    or pe.end(address=address) != address + len(expected)
                    or pe.read(
                        address=address,
                        size=len(expected),
                    )
                    != expected
                ):
                    raise ValueError(
                        f"共享 Combat 辅助函数变化：{check['name']}，{site}"
                    )
                first = address

    for check in proof["ripChecks"]:
        first = None
        for role, offsets in check["uses"].items():
            for offset in offsets:
                address, site = target(
                    role=role,
                    offset=offset,
                )
                if "literal" in check:
                    expected = bytes.fromhex(check["literal"])
                    valid = (
                        pe.read(
                            address=address,
                            size=len(expected),
                        )
                        == expected
                    )
                elif "expectedType" in check:
                    owner = metadata.get(name=check["expectedType"]) or {}
                    valid = owner.get("address") and read_uint(
                        address=address,
                        site=site,
                    ) == int(
                        owner["address"],
                        base=16,
                    )
                else:
                    # Constructors and readers must still share one global.
                    valid = pe.contains(address=address) and (
                        first is None or first == address
                    )
                if not valid:
                    raise ValueError(
                        f"共享 Combat 数据引用变化：{check['name']}，{site}"
                    )
                first = address

    for key, spec in proof["arrayLoads"].items():
        width = spec["elementSize"]
        for offset, index, count in spec["loads"]:
            address, site = target(
                role=spec["role"],
                offset=offset,
            )
            expected = b"".join(
                value.to_bytes(
                    length=width,
                    byteorder="little",
                )
                for value in proof[key][index : index + count]
            )
            if (
                len(expected) != width * count
                or pe.read(
                    address=address,
                    size=len(expected),
                )
                != expected
            ):
                raise ValueError(
                    f"共享 Combat 初始值变化：{key}[{index}:{index+count}]，{site}"
                )

    # Each registered delegate points to a 12-byte method descriptor. Its
    # third word is a relative code offset. Determine both bases independently
    # from Change and End, then cross-check with a separate Combat method.
    bases = None
    for role, offset in proof["callbackBindings"].items():
        slot, site = target(
            role="register_callbacks",
            offset=offset,
        )
        row = rows[role]
        method = metadata.get(name=row["type"])["methods"][row["method"]]
        record = read_uint(
            address=slot,
            site=site,
        )
        code = read_uint(
            address=record + 8,
            site=site,
            size=4,
        )
        current = (
            record - 12 * method["id"],
            int(
                row["address"],
                base=16,
            )
            - code,
        )
        if bases is not None and current != bases:
            raise ValueError(f"共享 Combat 回调绑定变化：{site} → {row['method']}")
        bases = current
    records, code_base = bases
    anchor = rows["on_enter"]
    method = metadata.get(name=anchor["type"])["methods"][anchor["method"]]
    if code_base + read_uint(
        address=records + 12 * method["id"] + 8,
        site=anchor["method"],
        size=4,
    ) != int(
        anchor["address"],
        base=16,
    ):
        raise ValueError(
            "共享 Combat 回调方法表与 onEnter 的地址不一致：" + anchor["method"]
        )


def verify_sources(metadata, pe):
    """Verify the actual method identities, field layout and read-only PE bytes."""
    for row in receipt()["methods"].values():
        method = (
            (metadata.get(name=row["type"]) or {})
            .get(
                "methods",
                {},
            )
            .get(row["method"])
        )
        identity = row["type"] + "." + row["method"]
        if not method or int(method["function"], 16) != int(row["address"], 16):
            raise ValueError("共享 Combat 方法身份或地址变化：" + identity)
        if "vtableIndex" in row and (
            method.get("vtable_index") != row["vtableIndex"]
            or method["returns"]["type"] != row["returns"]
            or [
                p["type"]
                for p in method.get(
                    "params",
                    [],
                )
            ]
            != row["parameters"]
        ):
            raise ValueError("共享 Combat 虚方法签名或槽变化：" + identity)
        start, end = int(row["address"], 16), int(row["end"], 16)
        body = pe.read(
            address=start,
            size=end - start,
        )
        expected = bytes.fromhex(row["nativeBytes"])
        if len(expected) != end - start or len(body) != len(expected):
            raise ValueError(
                f"共享 Combat 证据范围变化：{identity}，{start:#x} 至 {end:#x}"
            )
        if body != expected:
            offset = next(i for i in range(len(body)) if body[i] != expected[i])
            raise ValueError(f"共享 Combat 原生字节变化：{identity}+{offset:#x}")
    _verify_references(
        metadata=metadata,
        pe=pe,
    )
    for owner, expected in receipt()["layouts"].items():
        fields = metadata.fields(owner)
        for name, identity in expected.items():
            field = fields.get(name, {})
            if (
                field.get("type") != identity["type"]
                or field.get("offset_from_base") != identity["offset"]
            ):
                raise ValueError("共享 Combat 字段布局变化：" + owner + "." + name)
    for owner, expected in receipt()["enums"].items():
        fields = metadata.get(owner)["fields"]
        for name, value in expected.items():
            if (
                fields.get(
                    name,
                    {},
                ).get("default")
                != value
            ):
                raise ValueError("共享 Combat 枚举变化：" + owner + "." + name)


def _condition(identity, summary, expression, yes, no, **extra):
    return dict(
        id=identity,
        kind="condition",
        summary=summary,
        expression=expression,
        true=yes,
        false=no,
        **extra,
    )


def _effect(identity, summary, following, effect, **extra):
    return dict(
        id=identity,
        kind="mutation",
        effect=effect,
        summary=summary,
        next=following,
        **extra,
    )


def _boundary(identity, reason, following, **extra):
    return dict(id=identity, kind="unknown", reason=reason, next=following, **extra)


def _end():
    return dict(
        id="end",
        kind="return",
        value=None,
        returnType="void",
        summary="本次原生回调结束",
    )


def _raw(key, source):
    return runtime("combat:" + key, source)


def _eq(key, value, source):
    return compare("combat:" + key, value, source=source)


def _not(value):
    return dict(kind="not", item=value)


def _resource_selection(monster, resources):
    """Follow the exact package reference used by both EnemyParamHolder getters."""
    pack, sources = resources.package_value(
        enemy_id=monster["enemyId"],
        spec={
            "package": "STM/GameDesign/Enemy/Package/{enemy}_pkg.user.3.json",
            "fields": ["_ParamPack"],
        },
    )
    base = resources.reference(wrapper=pack["_BTableList"])
    if base != monster["btableList"]:
        raise ValueError("ParamPack 与行为表清单的基础列表不一致：" + base)
    link = pack["_OverrideBTableList"]
    override = resources.reference(wrapper=link) if link is not None else None
    slots = {}
    if override is not None:
        for field, reference in resources.read(relative=override).items():
            if not field.startswith("_Table_") or reference is None:
                continue
            slot = field.removeprefix("_Table_")
            source = resources.reference(wrapper=reference)
            slots[slot] = dict(
                resource=source,
                guid=resources.read(relative=source)["_ThisGuid"],
            )
            if slot in monster["slots"]:
                slots[slot]["baseGuid"] = resources.read(
                    relative=monster["slots"][slot]
                )["_ThisGuid"]
    return dict(
        package=sources[0],
        paramPack=sources[-1],
        baseList=base,
        overrideList=override,
        overrides=slots,
    )


def _has_retry_interrupt(monster, bindings, tables, resources):
    """Use only a reviewed table-zero binding and its own Guardian record."""
    binding = bindings.get(RETRY_SLOT)
    enum_value = receipt()["retryChargeGuardians"].get(monster["enemyId"])
    if not enum_value or not binding or "dispatchTarget" not in binding:
        return False
    target = tables[binding["dispatchTarget"]]
    if target["resource"] != binding["resource"] or target["tableIndex"] != 0:
        raise ValueError(
            "重新蓄力中断的调度目标与资源入口不一致：" + monster["enemyId"]
        )
    if resources is not None:
        base = resources.read(relative=monster["btableList"])
        ref = base["_Table_" + RETRY_SLOT]
        source = resources.reference(wrapper=ref)
        if (
            source != binding["resource"]
            or resources.read(relative=source)["_ExportBTableType"]
            != binding["dispatcherEvidence"]["type"]
        ):
            raise ValueError(
                "重新蓄力槽与 ParamPack 基础资源不一致：" + monster["enemyId"]
            )
        settings = resources.read(
            relative="STM/System/SystemSetting/EnemyManagerSetting.user.3.json"
        )
        common = resources.read(
            relative=resources.reference(wrapper=settings["_CommonData"])
        )
        rows = typed(value=common["_Data"])[1]["_ParamList"]
        guardians = [
            row["_IsGuardian"]
            for item in rows
            if (row := typed(value=item)[1])["EnumValue"] == enum_value
        ]
        if guardians != [True]:
            raise ValueError(
                "EnemyIndividualCommonData._IsGuardian 缺少唯一的护龙记录："
                + enum_value
            )
    return True


def build_combat_entries(model, monster, *, resources=None):
    """Build JSON-only event tables after the caller verified source identities.

    This pure construction entry point supports bounded regression fixtures.
    Production extraction must use attach_combat_entries, which verifies sources.
    No event receives a blanket verified or complete Combat status.
    """
    if monster["enemyId"] != model["enemyId"]:
        raise ValueError("共享 Combat 入口的怪物不匹配")
    METHODS = _suffixed_methods()
    selection = (
        _resource_selection(
            monster=monster,
            resources=resources,
        )
        if resources is not None
        else None
    )
    slots = receipt()["enums"]["app.EnemyDef.BTABLE_ID"]
    tables = {table["tableGuid"]: table for table in model["tables"]}
    bindings = {}
    for slot, source in monster["slots"].items():
        root = model.get("resourceEntries", {}).get(source)
        if root is not None:
            if (
                root.get("status") != "native_dispatch_table_zero_verified"
                or root.get("tableGuid") not in tables
            ):
                raise ValueError("共享 Combat 请求目标未经本资源原生调度器核实")
        bindings[slot] = dict(
            resource=source,
            **(
                {
                    "dispatchTarget": root["tableGuid"],
                    "dispatcherEvidence": root["evidence"],
                }
                if root
                else {}
            ),
        )
    if "COMBAT" not in bindings:
        raise ValueError("本怪物的实际 BTableList 缺少 Combat 槽")

    def queue(identity, slot, following, *, verified=False):
        return _effect(
            identity=identity,
            summary="排队请求 " + slot + " 行为表",
            following=following,
            effect="request_btable",
            requestedSlot=slot,
            requestedSlotId=slots[slot],
            changeRequestMode="verify_current_slot" if verified else "direct",
            waitUntilActionEnd={
                "status": "partial",
                "sourceKey": "combat:wait_until_action_end",
                "reason": "取本次请求前的等待策略结果，写入 _RequestMainBTable.IsWaitUntilActionEnd(+0x4c)",
            },
            **(
                {}
                if selection and slot in selection["overrides"]
                else bindings.get(
                    slot,
                    {},
                )
            ),
        )

    def request(identity, slot, following, *, verified=False):
        return dict(
            id=identity,
            kind="call",
            targetTable="combat-request-" + slot.lower() + "-direct",
            resume=following,
            summary="按实际恢复请求状态排队请求 " + slot,
            verifiedCurrentSlot=verified,
        )

    manager = _raw("controller_exists", FIELDS["controller_exists"])
    done_combat = _raw(
        "done_combat_begin",
        FIELDS["done_combat_begin"],
    )
    done_combat_em = _raw(
        "done_combat_em_begin",
        FIELDS["done_combat_em_begin"],
    )
    sign_exists = _raw(
        "state_sign_exists",
        FIELDS["state_sign_exists"],
    )
    begin_required = combined(
        "all", _not(done_combat), _not(done_combat_em), sign_exists
    )

    def pending_interrupt(value):
        return compare(
            key="ai_interrupt_next",
            value=value,
            source=FIELDS["next_interrupt"],
        )

    any_interrupt = _raw(
        key="any_interrupt",
        source=FIELDS["any_interrupt"],
    )
    initial_phase_guard = combined(
        "any",
        pending_interrupt(value=5),
        combined(
            "all",
            pending_interrupt(value=-1),
            _not(value=any_interrupt),
        ),
        runtime(
            key="ai_interrupt_exists:5",
            source=FIELDS["lead_interrupt_exists"],
        ),
    )
    evidence = {
        name: {key: value for key, value in row.items() if key != "nativeBytes"}
        for name, row in receipt()["methods"].items()
    }
    results = []

    def table(identity, name, method, nodes, *, entry=None, extra_evidence=()):
        result = dict(
            tableGuid=identity,
            tableIndex=-1,
            name=name,
            evidence=deepcopy(evidence[method]),
            nativeEvidence=[deepcopy(evidence[key]) for key in extra_evidence],
            flowStatus="partial",
            entry=entry or nodes[0]["id"],
            nodes=nodes,
            sharedCombatEvent=True,
        )
        results.append(result)
        return result

    has_retry = _has_retry_interrupt(
        monster=monster,
        bindings=bindings,
        tables=tables,
        resources=resources,
    )
    request_slots = ["COMBAT", "STATE_SIGN"]
    if has_retry:
        request_slots.append(RETRY_SLOT)
    for slot in request_slots:
        default_wait = receipt()["waitDefaults"][slots[slot]]
        table(
            identity="combat-request-" + slot.lower() + "-direct",
            name="排队切换 " + slot + "：先处理恢复请求与跳表",
            method=METHODS["request_change"],
            nodes=[
                # All three slots use an empty nullable argument and bypass
                # neither the event nor the current-action checks.
                _condition(
                    identity="wait_policy",
                    summary="AI 正在重启？",
                    expression=_raw(
                        key="is_restart",
                        source=FIELDS["restart"],
                    ),
                    yes="wait",
                    no="reaction",
                    nativeEvidence=deepcopy(evidence[METHODS["wait_until_action_end"]]),
                    callerScope=True,
                ),
                _condition(
                    identity="reaction",
                    summary="有待清除的机关反应取消标志？",
                    expression=_raw(
                        key="reaction_cancel",
                        source=FIELDS["wait_policy_flag"],
                    ),
                    yes="clear_reaction",
                    no="event",
                ),
                _effect(
                    identity="clear_reaction",
                    summary="清除机关反应取消标志，本次不等待动作结束",
                    following="no_wait",
                    effect="set_runtime_field",
                    field=FIELDS["wait_policy_flag"],
                    value=False,
                    writes={"combat:reaction_cancel": False},
                ),
                _condition(
                    identity="event",
                    summary="过场结束请求中存在有效事件编号？",
                    expression=compare(
                        key="combat:cutscene_end_event_id",
                        value=-1,
                        operator="ne",
                        source=FIELDS["cutscene_end"],
                    ),
                    yes="wait",
                    no="gather_schedule",
                ),
                _effect(
                    identity="gather_schedule",
                    summary="检查集合迁移并在需要时重算区域调度",
                    following="entry_life",
                    effect="native_helper_call",
                    method=METHODS["gather_schedule"],
                    nativeTarget=evidence[METHODS["gather_schedule"]]["address"],
                    reason="后续判断使用本次调用返回后的调度类别",
                ),
                _condition(
                    identity="entry_life",
                    summary="区域调度为登场且当前行为表为 LIFE？",
                    expression=combined(
                        "all",
                        _eq(
                            key="schedule_type",
                            value=24,
                            source=FIELDS["schedule_type"],
                        ),
                        _eq(
                            key="current_btable_slot",
                            value=slots["LIFE"],
                            source=FIELDS["current_btable_slot"],
                        ),
                    ),
                    yes="no_wait",
                    no="wait" if default_wait else "action_wait",
                ),
                # With a true default both action-attribute outcomes wait.
                *(
                    []
                    if default_wait
                    else [
                        _condition(
                            identity="action_wait",
                            summary="当前动作带有 BTABLE_WAIT 或 LIFE_LOOP_MULTI_END 属性？",
                            expression=combined(
                                "all",
                                _raw(
                                    key="current_action_exists",
                                    source=FIELDS["current_action"],
                                ),
                                combined(
                                    "any",
                                    _raw(
                                        key="action_attr:31",
                                        source=FIELDS["action_attr"]
                                        + "[BTABLE_WAIT=31]",
                                    ),
                                    _raw(
                                        key="action_attr:29",
                                        source=FIELDS["action_attr"]
                                        + "[LIFE_LOOP_MULTI_END=29]",
                                    ),
                                ),
                            ),
                            yes="wait",
                            no="no_wait",
                            reason="调用方未指定等待位；COMBAT 和 STATE_SIGN 均不在例外掩码内，默认等待位均为 0",
                        )
                    ]
                ),
                *[
                    _effect(
                        identity="wait" if wait else "no_wait",
                        summary=(
                            "本次请求等待当前动作结束"
                            if wait
                            else "本次请求不等待当前动作结束"
                        ),
                        following="resume_pending",
                        effect="set_runtime_field",
                        field="combat:wait_until_action_end",
                        value=wait,
                    )
                    for wait in (True, False)
                ],
                _condition(
                    "resume_pending",
                    "存在跳表恢复请求？",
                    _raw(
                        "jump_resume_requested",
                        FIELDS["jump_resume_requested"],
                    ),
                    "same_main",
                    "queue",
                ),
                _condition(
                    "same_main",
                    "待恢复主表的当前槽已经是请求槽？",
                    _eq(
                        "scheduler_current_main_slot",
                        receipt()["enums"]["app.EnemyDef.BTABLE_ID"][slot],
                        FIELDS["current_main_slot"],
                    ),
                    "end",
                    "clear_resume",
                ),
                _effect(
                    "clear_resume",
                    "取消本次跳表恢复请求",
                    "queue",
                    "set_runtime_field",
                    field=FIELDS["jump_resume_requested"],
                    value=False,
                ),
                queue(
                    identity="queue",
                    slot=slot,
                    following="jump_valid",
                ),
                _condition(
                    "jump_valid",
                    "当前跳表管理器有效？",
                    _raw(
                        "jump_manager_valid",
                        FIELDS["jump_manager_valid"],
                    ),
                    "clear_jump",
                    "end",
                ),
                _effect(
                    "clear_jump",
                    "清除当前跳表槽并重置跳表管理器",
                    "end",
                    "clear_jump_manager",
                    fields={"_CurrentJumpBTable.ID": -1},
                    nativeTarget=NATIVE_TARGETS["clear_jump"],
                    reason="setupTable(null,false,true,false)；此操作不把主表恢复到根",
                ),
                _end(),
            ],
            extra_evidence=(
                METHODS["wait_until_action_end"],
                METHODS["wait_defaults"],
                METHODS["gather_schedule"],
                METHODS["current_action"],
                METHODS["manager_valid"],
            ),
        )

    table(
        "combat-request-verify",
        "核对当前槽后请求 Combat",
        METHODS["request_verify"],
        [
            _condition(
                "same_slot",
                "当前实际槽已经是 COMBAT？",
                _eq(
                    "current_btable_slot",
                    1,
                    FIELDS["current_btable_slot"],
                ),
                "clear_pending",
                "queue",
            ),
            _effect(
                "clear_pending",
                "取消已有主表待处理请求（存在时）",
                "end",
                "clear_pending_main_request",
                guard="_RequestMainBTable.ID != NONE=-1",
                fields={
                    "_RequestMainBTable.ID": -1,
                    "_RequestMainBTable.IsWaitUntilActionEnd": False,
                    "_RequestMainBTable.IsOverride": False,
                },
                reason="同一当前槽不会重新排队请求，也不会自动把当前位置改回根",
            ),
            request("queue", "COMBAT", "end", verified=True),
            _end(),
        ],
        extra_evidence=(
            METHODS["wait_until_action_end"],
            METHODS["request_change"],
        ),
    )
    table(
        "combat-change-begin",
        "选择战斗开始提示或持续战斗",
        METHODS["change_state"],
        [
            _condition(
                "begin",
                "尚未完成开战动作且存在 STATE_SIGN 表？",
                begin_required,
                "queue_sign",
                "combat",
            ),
            request("queue_sign", "STATE_SIGN", "sign_type"),
            _effect(
                "sign_type",
                "状态提示类型设为 COMBAT_BEGIN",
                "phase_begin",
                "set_runtime_field",
                field=FIELDS["state_sign_type"],
                value=5,
            ),
            _effect(
                "phase_begin",
                "Combat 阶段设为 BEGIN",
                "end",
                "set_runtime_field",
                field=FIELDS["combat_state"],
                value=0,
            ),
            dict(
                id="combat",
                kind="call",
                targetTable="combat-request-verify",
                resume="phase_update",
                summary="changeState(BEGIN,false) 转入 UPDATE 时核对当前 Combat 槽",
            ),
            _effect(
                "phase_update",
                "Combat 阶段设为 UPDATE",
                "end",
                "set_runtime_field",
                field=FIELDS["combat_state"],
                value=1,
            ),
            _end(),
        ],
        extra_evidence=(
            METHODS["request_change"],
            METHODS["wait_until_action_end"],
        ),
    )
    activation = deepcopy(COMBAT_MINICOMPONENTS)
    table(
        identity="combat-enter",
        name="进入战斗：初始化、阶段选择及探测器",
        method=METHODS["on_enter"],
        nodes=[
            _effect(
                "activate",
                "启用本次战斗所需的 MiniComponent",
                "component_setup",
                "activate_minicomponents",
                componentIds=activation,
                reason="onEnter 中的 activateComponentBase 调用；组件内部的执行语义另行核查",
            ),
            _boundary(
                "component_setup",
                "AfterBTableOnce 中索引8对应组件存在且类型匹配时调用 activateSetup；组件内部更新逻辑尚未全部恢复",
                "area_target",
            ),
            _effect(
                "area_target",
                "将目标子区域设为当前子区域",
                "manager",
                "native_helper_call",
                nativeTarget=NATIVE_TARGETS["area_target"],
                method=HELPER_METHODS["area_target"],
            ),
            _condition("manager", "主控制器存在？", manager, "reset_flags", "end"),
            _effect(
                "reset_flags",
                "清除隐藏技能丢失和保留目标重置标志",
                "schedule",
                "set_runtime_fields",
                fields={
                    FIELDS["hiding_skill_lost"]: False,
                    FIELDS["reserved_reset_dest"]: False,
                },
            ),
            _boundary(
                "schedule",
                "按区域迁移类别、下一个中断及当前调度重新计算区域迁移，并可能变更调度类别和发送同步包；这些 helper 的完整副作用尚未逐项恢复",
                "initial_phase",
                nativeTargets=list(NATIVE_TARGETS["area_schedule"]),
            ),
            _condition(
                identity="initial_phase",
                summary="待处理中断为引导、没有待处理和活动中断，或中断栈中含引导？",
                expression=initial_phase_guard,
                yes="change_begin",
                no="send_detector",
            ),
            dict(
                id="change_begin",
                kind="call",
                targetTable="combat-change-begin",
                resume="send_detector",
            ),
            _condition(
                "send_detector",
                "请求发送探测器且未禁止发送？",
                combined(
                    "all",
                    combined(
                        "any",
                        _raw("send_detector", FIELDS["send_detector"]),
                        _raw("auto_send_detector", FIELDS["auto_send_detector"]),
                    ),
                    _not(
                        _raw(
                            "disable_send_detector",
                            FIELDS["disable_send_detector"],
                        )
                    ),
                ),
                "detector_event",
                "clear_detector",
            ),
            _boundary(
                "detector_event",
                "构造并提交 Combat 探测器事件；事件对象与接收方完整行为尚未恢复",
                "clear_detector",
                nativeTargets=list(NATIVE_TARGETS["detector_event"]),
            ),
            _effect(
                "clear_detector",
                "清除一次发送请求和禁止发送标志",
                "end",
                "set_runtime_fields",
                fields={
                    FIELDS["send_detector"]: False,
                    FIELDS["disable_send_detector"]: False,
                },
            ),
            _end(),
        ],
        extra_evidence=(METHODS["change_state"],),
    )
    table(
        "combat-return-interrupt",
        "从中断返回：重新选择战斗阶段",
        METHODS["on_return_interrupt"],
        [
            _condition("manager", "主控制器存在？", manager, "choose", "end"),
            dict(
                id="choose",
                kind="call",
                targetTable="combat-change-begin",
                resume="end",
                summary="原生尾跳 changeState(BEGIN,false)；由完成标志和 STATE_SIGN 存在性决定阶段",
            ),
            _end(),
        ],
        extra_evidence=(METHODS["change_state"],),
    )
    table(
        "combat-restart",
        "重启 Combat 回调",
        METHODS["on_restart"],
        [
            _effect(
                "activate",
                "重新启用战斗 MiniComponent",
                "request_guard",
                "activate_minicomponents",
                componentIds=activation,
            ),
            _condition(
                "request_guard",
                "主控制器存在且第一个重启参数为真？",
                combined(
                    "all",
                    manager,
                    _raw(
                        "restart_request",
                        "onRestart 的第一个 Boolean 参数（r8b）；第二个参数不参与当前原生分支",
                    ),
                ),
                "queue",
                "end",
            ),
            request("queue", "COMBAT", "phase"),
            _effect(
                "phase",
                "Combat 阶段设为 UPDATE",
                "end",
                "set_runtime_field",
                field=FIELDS["combat_state"],
                value=1,
            ),
            _end(),
        ],
        extra_evidence=(
            METHODS["request_change"],
            METHODS["wait_until_action_end"],
        ),
    )
    # +0x100 returns a nullable level, not a second instance field. The
    # base implementation returns null. Only Obstacle and Flash override it.
    levels = receipt()["interruptLevels"]
    instance = _raw(
        key="interrupt_instance_exists",
        source=FIELDS["interrupt_instance"],
    )
    table(
        identity="combat-table-end",
        name="行为表结束：检查中断权限后继续 Combat",
        method=METHODS["on_table_end"],
        nodes=[
            _condition(
                identity="interrupt",
                summary="存在待处理中断？",
                expression=_not(value=pending_interrupt(value=-1)),
                yes="obstacle",
                no="stack_levels",
            ),
            _condition(
                identity="obstacle",
                summary="待处理的是障碍中断且实例因机关绕行指定了等级 0？",
                expression=combined(
                    "all",
                    pending_interrupt(value=4),
                    instance,
                    _eq(
                        key="obstacle_type",
                        value=8,
                        source=FIELDS["obstacle_type"],
                    ),
                ),
                yes="stack_levels",
                no="flash",
            ),
            _condition(
                identity="flash",
                summary="待处理的闪光中断实例因区域战斗移动或跟随移动指定了等级 1？",
                expression=combined(
                    "all",
                    pending_interrupt(value=15),
                    instance,
                    combined(
                        "any",
                        *(
                            compare(
                                key=key,
                                value=state,
                                source=FIELDS[source],
                            )
                            for key, source in (
                                ("ai_state_pending", "next_ai_state"),
                                ("ai_state_current", "current_ai_state"),
                            )
                            for state in (8, 9)
                        ),
                    ),
                ),
                yes="end",
                no="default_level",
                reason="闪光的实例覆盖为 ACCEPT_FORCE_ONLY=1，默认值为 DENY_ALL=2，两者均达到本次阈值",
            ),
            _condition(
                identity="default_level",
                summary="待处理中断的默认等级达到 1 或 2？",
                expression=combined(
                    "any",
                    *(
                        pending_interrupt(value=i)
                        for i, level in enumerate(iterable=levels)
                        if level >= 1
                    ),
                ),
                yes="end",
                no="stack_levels",
                reason="未取得实例覆盖时按 EnemyDef.InterruptIDToAcceptChangeState 的默认表查值，等级 0 继续检查中断栈",
            ),
            _condition(
                identity="stack_levels",
                summary="中断栈中存在等级 1 或 2 的中断？",
                expression=combined(
                    "any",
                    *(
                        _raw(
                            key=f"interrupt_level_exists:{level}",
                            source=f"{FIELDS['interrupt_level']}[{level}]",
                        )
                        for level in (1, 2)
                    ),
                ),
                yes="end",
                no="manager",
                reason="读取 Nullable<Boolean> 的有效值。等级 1 未缓存时先遍历栈，按每个中断实例的实际等级重建缓存",
            ),
            _condition("manager", "主控制器存在？", manager, "smoke", "end"),
            _effect(
                "smoke",
                "刷新每个目标的烟雾状态",
                "phase",
                "native_helper_call",
                nativeTarget=NATIVE_TARGETS["smoke"],
                method=HELPER_METHODS["smoke"],
            ),
            _condition(
                "phase",
                "阶段为 UPDATE，或 BEGIN 阶段结束的是 STATE_SIGN？",
                combined(
                    "any",
                    _eq("phase", 1, FIELDS["combat_state_update"]),
                    combined(
                        "all",
                        _eq("phase", 0, FIELDS["combat_state_begin"]),
                        _eq(
                            "ended_btable_slot",
                            25,
                            "onBTableEnd 的实际槽参数，STATE_SIGN=25",
                        ),
                    ),
                ),
                "queue",
                "end",
            ),
            dict(
                id="queue",
                kind="call",
                targetTable="combat-request-verify",
                resume="set_update",
            ),
            _effect(
                "set_update",
                "Combat 阶段设为 UPDATE",
                "end",
                "set_runtime_field",
                field=FIELDS["combat_state"],
                value=1,
            ),
            _end(),
        ],
        extra_evidence=(
            METHODS["higher_interrupt"],
            METHODS["interrupt_cache"],
            METHODS["interrupt_level"],
            METHODS["interrupt_defaults"],
            METHODS["interrupt_override"],
            METHODS["obstacle_override"],
            METHODS["flash_override"],
        ),
    )
    table(
        "combat-table-change",
        "STATE_SIGN 开始执行时记录开战完成标志",
        METHODS["on_table_change"],
        [
            _condition(
                "slot",
                "变化后的实际槽为 STATE_SIGN？",
                _eq(
                    "changed_btable_slot",
                    25,
                    "onBTableChange 的实际参数；STATE_SIGN=25",
                ),
                "done",
                "end",
            ),
            _effect(
                "done",
                "记录 DONE_COMBAT_BEGIN_ACTION=true",
                "activate",
                "set_runtime_field",
                field="cEnemyContext._FlagArray[DONE_COMBAT_BEGIN_ACTION=0]",
                value=True,
                reason="标志在 STATE_SIGN 表切换回调时写入，不能改成该表所有动作结束后才写入",
            ),
            _effect(
                "activate",
                "启用 CtrlUpdate 组件72",
                "end",
                "activate_minicomponents",
                componentIds=deepcopy(COMBAT_STATE_SIGN_COMPONENTS),
                reason=f"原生内联检查组件存在后，按组件当前激活状态写入{COMBAT_STATE_SIGN_COMPONENT_WRITES}；组件内部功能尚未恢复",
            ),
            _end(),
        ],
    )

    for event, label, offset in (("change", "切换", "0x80"), ("end", "结束", "0x88")):
        method = "onBTable" + event.title()
        table(
            identity="combat-dispatch-" + event,
            name="行为表" + label + "事件：按活动中断或当前状态分派",
            method=METHODS["dispatch_" + event],
            nodes=[
                _condition(
                    identity="active",
                    summary="当前有活动中断？",
                    expression=any_interrupt,
                    yes="notify_interrupt",
                    no="invalid",
                ),
                _effect(
                    identity="notify_interrupt",
                    summary="只通知当前中断，结束本次分派",
                    following="end",
                    effect="native_helper_call",
                    method=method,
                    nativeTarget=f"_AIInterrputs(+0xc0)[_CurrentAIInterruptID(+0xf0)] 虚方法 +{offset}",
                    reason="向当前中断传入事件的实际槽号，中断自身的处理逻辑尚未展开",
                ),
                _condition(
                    identity="invalid",
                    summary="当前没有有效的 AI 状态？",
                    expression=compare(
                        key="ai_state_current",
                        value=-1,
                        source=FIELDS["current_ai_state"],
                    ),
                    yes="end",
                    no="combat",
                ),
                _condition(
                    identity="combat",
                    summary="当前 AI 状态为 COMBAT？",
                    expression=compare(
                        key="ai_state_current",
                        value=2,
                        source=FIELDS["current_ai_state"],
                    ),
                    yes="notify_combat",
                    no="notify_other",
                ),
                dict(
                    id="notify_combat",
                    kind="call",
                    targetTable="combat-table-" + event,
                    resume="end",
                    summary="将事件的实际槽号传给 Combat." + method,
                ),
                _effect(
                    identity="notify_other",
                    summary="只通知当前非 Combat 状态",
                    following="end",
                    effect="native_helper_call",
                    method=method,
                    nativeTarget=f"_AIStates(+0xb8)[_CurrentAIStateID(+0xfc)] 虚方法 +{offset}",
                    reason="该状态的回调逻辑尚未展开",
                ),
                _end(),
            ],
            extra_evidence=(
                METHODS["register_callbacks"],
                METHODS["on_table_" + event],
            ),
        )

    def scheduler_channel(channel):
        prefix = "scheduler:" + channel + ":"

        def raw(key, source):
            return runtime(prefix + key, source)

        def relation(key, value, operator="eq", source=""):
            return compare(prefix + key, value, operator, source=source)

        current = "_Current" + channel.title() + "BTable"
        pending = "_Request" + channel.title() + "BTable"
        needs_update = _raw("btable_request_update", FIELDS["btable_request_update"])
        pending_exists = relation("pending_slot", -1, "ne", pending + ".ID；NONE=-1")

        def declared(key, names):
            # onLoad copies the misspelled serialized field at +0xb8 to
            # array index 14 (ESCAPE_SAFETY). The field order is not slot order.
            ids = [
                slots["ESCAPE_SAFETY" if name == "ESCAPE_SAFTY" else name]
                for name in names
            ]
            if not ids:
                return dict(
                    kind="constant",
                    value=False,
                )
            return combined(
                "any",
                *(
                    relation(
                        key=key,
                        value=i,
                        source="ParamPack 声明的行为表槽编号",
                    )
                    for i in ids
                ),
            )

        def ready(key, source):
            # The helper invokes virtual +0x50 only for a non-null handle
            # with a clear flag. Success stores 1 at +0x39. An initial zero
            # alone does not determine the outcome of that call.
            return combined(
                "any",
                _not(
                    value=raw(
                        key=key + "_handle",
                        source=source + " 的 +0x10 指针非空",
                    )
                ),
                raw(
                    key=key + "_ready",
                    source=source
                    + " 的 +0x10→+0x39 已置位，或本次检查成功写入 1。初值为 0 且未观察到慢路径结果时缺省此项",
                ),
            )

        def available(position, kind):
            key = position + "_" + kind
            getter = "getBTable" if kind == "base" else "getOverrideBTable"
            source = f"EnemyParamHolder.{getter}({position}.ID)"
            return combined(
                "all",
                ready(
                    key=kind + "_list",
                    source="ParamPack."
                    + ("_BTableList" if kind == "base" else "_OverrideBTableList"),
                ),
                raw(
                    key=kind + "_array",
                    source=getter + "：" + FIELDS["slot_array"],
                ),
                raw(
                    key=key + "_exists",
                    source=source + " 对应的 _TableList[ID] 指针非空",
                ),
                ready(
                    key=key,
                    source=source,
                ),
            )

        overrides = selection["overrides"] if selection else {}
        refresh_slots = [
            slot
            for slot, item in overrides.items()
            if "baseGuid" in item and item["baseGuid"] != item["guid"]
        ]
        refresh = []
        if refresh_slots:
            refresh.extend(
                [
                    _condition(
                        identity="refresh_guard",
                        summary="当前普通槽的基础表和覆盖表都可用，且资源 GUID 不同？",
                        expression=combined(
                            "all",
                            declared(
                                key="current_slot",
                                names=refresh_slots,
                            ),
                            available(
                                position="current",
                                kind="base",
                            ),
                            available(
                                position="current",
                                kind="override",
                            ),
                        ),
                        yes="refresh",
                        no="blocked",
                    ),
                    _condition(
                        identity="refresh",
                        summary="当前槽启用覆盖表？",
                        expression=raw(
                            key="current_override_enabled",
                            source=FIELDS["override_enabled"],
                        ),
                        yes="enable_override",
                        no="disable_override",
                    ),
                    _condition(
                        identity="enable_override",
                        summary="当前使用的还是基础表？",
                        expression=_not(
                            value=raw(
                                key="current_override",
                                source=current + ".IsOverride",
                            )
                        ),
                        yes="refresh_override",
                        no="blocked",
                    ),
                    _condition(
                        identity="disable_override",
                        summary="有更新请求且当前使用覆盖表？",
                        expression=combined(
                            "all",
                            needs_update,
                            raw(
                                key="current_override",
                                source=current + ".IsOverride",
                            ),
                        ),
                        yes="refresh_base",
                        no="blocked",
                    ),
                    *[
                        _effect(
                            identity=(
                                "refresh_override" if use_override else "refresh_base"
                            ),
                            summary=(
                                "复制当前请求并启用覆盖表"
                                if use_override
                                else "复制当前请求并停用覆盖表"
                            ),
                            following="resource",
                            effect="copy_runtime_field",
                            sourceKey=current,
                            targetKey=pending,
                            writes={
                                pending + ".IsOverride": use_override,
                                prefix + "update_eligible": True,
                            },
                            reason="复制槽、等待位和覆盖位，再改写覆盖位并取得本次更新许可，跳过等待判断",
                        )
                        for use_override in (True, False)
                    ],
                ]
            )
        elif selection is None:
            refresh.append(
                _boundary(
                    identity="refresh_guard",
                    reason="缺少 ParamPack，无法判定当前槽是否可自动刷新",
                    following="blocked",
                )
            )

        def install(identity, label, **extra):
            return _effect(
                identity=identity,
                summary="安装" + label + "，清除待请求编号并允许本次更新",
                following="change_callback",
                effect="install_requested_btable",
                channel=channel,
                currentFields=current,
                pendingFields=pending,
                writes={prefix + "update_eligible": True},
                reason="复制请求到当前槽，setupTable(selectedResource,true,true)，只清除待请求 ID。仅选中普通覆盖资源时强制写入 IsOverride=true",
                **extra,
            )

        ordinary = []
        if overrides:
            ordinary.extend(
                [
                    _condition(
                        identity="select_override",
                        summary="请求槽有覆盖表、覆盖位已开启且覆盖资源可用？",
                        expression=combined(
                            "all",
                            declared(
                                key="pending_slot",
                                names=overrides,
                            ),
                            raw(
                                key="pending_override_enabled",
                                source=FIELDS["override_enabled"],
                            ),
                            available(
                                position="pending",
                                kind="override",
                            ),
                        ),
                        yes="mark_override",
                        no="base",
                    ),
                    _effect(
                        identity="mark_override",
                        summary="标记待请求使用覆盖表",
                        following="install_override",
                        effect="set_runtime_field",
                        field=pending + ".IsOverride",
                        value=True,
                    ),
                    install(
                        identity="install_override",
                        label="覆盖表",
                    ),
                ]
            )
        elif selection is None:
            ordinary.append(
                _boundary(
                    identity="select_override",
                    reason="缺少 ParamPack，无法判定覆盖资源",
                    following="blocked",
                )
            )
        waits = combined(
            "all",
            _not(needs_update),
            raw(
                "pending_wait",
                pending
                + ".IsWaitUntilActionEnd（结构偏移+4；检查的是待请求，不是当前表）",
            ),
            combined(
                "any",
                relation("pending_slot", 41, source=pending + ".ID；STORY=41"),
                relation("current_slot", 41, "ne", current + ".ID；STORY=41"),
            ),
        )
        manager_export = raw("manager_export", FIELDS["manager_export"])
        operator_exists = raw("operator_exists", FIELDS["operator_exists"])
        manager_valid = combined(
            "any",
            manager_export,
            combined(
                "all",
                operator_exists,
                relation(
                    "operator_table_count",
                    0,
                    "ne",
                    FIELDS["operator_table_count"],
                ),
            ),
        )
        root_index = dict(
            kind="compare",
            operator="eq",
            left=runtime(prefix + "saved_table", FIELDS["saved_table"]),
            right=runtime(
                prefix + "export_root_index",
                FIELDS["export_root_index"],
            ),
        )
        at_root = combined(
            "all",
            operator_exists,
            combined(
                "any",
                combined(
                    "all",
                    manager_export,
                    combined(
                        "any",
                        relation(
                            "saved_table",
                            0,
                            source=FIELDS["saved_table"],
                        ),
                        root_index,
                    ),
                ),
                combined(
                    "all",
                    _not(manager_export),
                    relation("saved_table", 0, "le", FIELDS["saved_table_plain"]),
                ),
            ),
            relation("saved_pc", 0, "le", FIELDS["saved_pc"]),
            relation("saved_command", 0, "le", FIELDS["saved_command"]),
        )
        nodes = [
            _effect(
                "eligibility",
                "本次更新许可取 BTable 的实际请求更新标志",
                "pending",
                "copy_runtime_field",
                sourceKey="combat:btable_request_update",
                targetKey=prefix + "update_eligible",
                reason="updateBTable 局部 bVar13 初值来自 _IsReuqestUpdateBTable；成功换表后会设为true",
            ),
            _condition(
                identity="pending",
                summary="已有待切换行为表？",
                expression=pending_exists,
                yes="wait",
                no="refresh_guard" if refresh else "blocked",
            ),
            *refresh,
            _condition(
                identity="wait",
                summary="待请求要求等待且本帧未获更新许可？",
                expression=waits,
                yes="end",
                no="resource",
            ),
            _condition(
                identity="resource",
                summary="请求槽为 STORY？",
                expression=relation(
                    key="pending_slot",
                    value=slots["STORY"],
                    source=pending + ".ID",
                ),
                yes="story",
                no="select_override" if ordinary else "base",
            ),
            _condition(
                identity="story",
                summary="剧情指定的行为表存在且可用？",
                expression=combined(
                    "all",
                    raw(
                        key="story_exists",
                        source=FIELDS["override_story"] + " != null",
                    ),
                    ready(
                        key="story",
                        source=FIELDS["override_story"],
                    ),
                ),
                yes="install_story",
                no="blocked",
            ),
            install(
                identity="install_story",
                label="剧情指定的行为表",
            ),
            *ordinary,
            _condition(
                identity="base",
                summary="请求槽在基础表中有资源且当前可用？",
                expression=combined(
                    "all",
                    declared(
                        key="pending_slot",
                        names=bindings,
                    ),
                    available(
                        position="pending",
                        kind="base",
                    ),
                ),
                yes="install",
                no="blocked",
            ),
            install(
                identity="install",
                label="基础表",
            ),
            _effect(
                identity="change_callback",
                summary="通知实际槽变化 OnBTableChange",
                following="dispatch_change",
                effect="emit_btable_callback",
                channel=channel,
                callback="OnBTableChange",
                slotKey=prefix + "current_slot",
                targetKey="combat:changed_btable_slot",
            ),
            dict(
                id="dispatch_change",
                kind="call",
                targetTable="combat-dispatch-change",
                resume="blocked",
                summary="进入已注册的 AIStateManager 槽变化回调，其他订阅者的副作用另计",
            ),
            _condition(
                "blocked",
                "持续或永久标志禁止 BTable 更新？",
                combined(
                    "any",
                    _raw(
                        "permanent_disable_btable",
                        FIELDS["permanent_disable_btable"],
                    ),
                    _raw(
                        "continue_disable_btable",
                        FIELDS["continue_disable_btable"],
                    ),
                ),
                "end",
                "execute_guard",
            ),
            _condition(
                "execute_guard",
                "本次获得更新许可且管理器有效？",
                combined(
                    "all",
                    raw(
                        "update_eligible",
                        "本次调用局部 bVar13：请求更新标志或成功安装待请求",
                    ),
                    manager_valid,
                ),
                "root",
                "end",
            ),
            _condition(
                "root",
                "当前保存位置是行为表根位置？",
                at_root,
                "begin_callback",
                "execute",
            ),
            _effect(
                "begin_callback",
                "通知表从根位置开始 OnBTableBegin",
                "execute",
                "emit_btable_callback",
                channel=channel,
                callback="OnBTableBegin",
                slotKey=prefix + "current_slot",
                reason="真实 getter 同时核对Table、PC与命令保存位置，不把每帧更新都当作重新进入根",
            ),
            _effect(
                "execute",
                "执行该管理器保存位置上的行为逻辑",
                "ended",
                "update_btable_manager",
                channel=channel,
                nativeEvidence=deepcopy(evidence[METHODS["update_table"]]),
                reason=FIELDS["execute_reason"],
            ),
            _condition(
                "ended",
                "该管理器的真实 IsTableEnd 标志为真？",
                raw(
                    "manager_table_end",
                    FIELDS["manager_table_end"],
                ),
                "end_callback",
                "end",
            ),
            _effect(
                identity="end_callback",
                summary="发送实际槽的 OnBTableEnd 回调",
                following="dispatch_end",
                effect="emit_btable_callback",
                channel=channel,
                callback="OnBTableEnd",
                slotKey=prefix + "current_slot",
                targetKey="combat:ended_btable_slot",
            ),
            dict(
                id="dispatch_end",
                kind="call",
                targetTable="combat-dispatch-end",
                resume="end",
                summary="进入已注册的 AIStateManager 表结束回调，其他订阅者的副作用另计",
            ),
            _end(),
        ]
        table(
            identity="combat-scheduler-" + channel,
            name=("跳表" if channel == "jump" else "主表") + "请求、等待与执行",
            method=METHODS["update_btable"],
            nodes=nodes,
            extra_evidence=(
                METHODS["manager_valid"],
                METHODS["table_root"],
                METHODS["update_table"],
                METHODS["load_slots"],
                METHODS["base_table"],
                METHODS["override_table"],
                METHODS["register_callbacks"],
            ),
        )

    scheduler_channel("jump")
    scheduler_channel("main")
    table(
        "combat-scheduler-update",
        "逐帧调度：跳表优先及保存位置恢复",
        METHODS["update"],
        [
            _condition(
                "enabled",
                "本帧允许 BTable 更新？",
                _raw(
                    "need_btable_update",
                    FIELDS["need_btable_update"],
                ),
                "resume_requested",
                "end",
            ),
            _condition(
                "resume_requested",
                "已请求从跳表恢复？",
                _raw(
                    "jump_resume_requested",
                    FIELDS["jump_resume_requested"],
                ),
                "restore",
                "jump_update",
            ),
            _boundary(
                "restore",
                "先通知主表槽变化，清除跳表及其目标备份，再恢复主表保存的 table/PC/命令位置；原生 export 与普通表恢复路径不同，尚未全部接到已恢复节点",
                "end",
                nativeTargets=list(NATIVE_TARGETS["restore"]),
                resumeScope="saved_main_table_position",
                freshRoot=False,
            ),
            dict(
                id="jump_update",
                kind="call",
                targetTable="combat-scheduler-jump",
                resume="jump_active",
                summary="先处理跳表的待请求、等待与保存位置执行",
            ),
            _condition(
                "jump_active",
                "跳表管理器仍有效？",
                _raw(
                    "jump_manager_valid",
                    FIELDS["jump_manager_active"],
                ),
                "end",
                "main_update",
            ),
            dict(
                id="main_update",
                kind="call",
                targetTable="combat-scheduler-main",
                resume="end",
                summary="跳表无效时处理主表；当前槽和保存位置独立",
            ),
            _end(),
        ],
        extra_evidence=(
            METHODS["update_btable"],
            METHODS["resume_jump"],
            METHODS["update_table"],
            METHODS["check_update"],
        ),
    )
    retry_entries = []
    if has_retry:
        # The interruption is dispatched independently of Combat. Enter and
        # completion each query the live area, even within the same frame.
        pool_evidence = (METHODS["lime_pool"], METHODS["individual_common"])
        interrupt_id = receipt()["enums"]["app.EnemyDef.AI_INTERRUPT_ID"][RETRY_SLOT]

        def pool_query(callback, yes, no):
            return _condition(
                identity="pool",
                summary="当前区域有可用的石灰池？",
                expression=compare(
                    key="combat:lime_pool_count:" + callback,
                    value=0,
                    operator="gt",
                    source=FIELDS["lime_pool_count"],
                ),
                yes=yes,
                no=no,
            )

        def retry_event(callback, name, nodes, extra_evidence=()):
            identity = "interrupt-depletion-retry-" + callback
            method = METHODS["retry_" + callback]
            event = table(
                identity=identity,
                name=name,
                method=method,
                nodes=nodes,
                extra_evidence=extra_evidence,
            )
            event["interruptId"] = interrupt_id
            retry_entries.append(("interrupt", name, identity, method))

        for callback, name in (
            ("enter", "进入力竭后重新蓄力中断"),
            ("restart", "重启力竭后重新蓄力中断"),
            ("return", "返回力竭后重新蓄力中断"),
        ):
            nodes = []
            if callback == "enter":
                nodes.extend(
                    [
                        pool_query(
                            callback=callback,
                            yes="clear_retry",
                            no="end",
                        ),
                        _effect(
                            identity="clear_retry",
                            summary="清除重新蓄力标志",
                            following="master",
                            effect="set_runtime_field",
                            field=FIELDS["retry_flag"],
                            value=False,
                            writes={RETRY_FLAG: False},
                        ),
                    ]
                )
            elif callback == "restart":
                nodes.append(
                    _condition(
                        identity="restart_arg",
                        summary="重启回调的第一个参数为真？",
                        expression=_raw(
                            key="retry_restart_arg",
                            source=FIELDS["retry_restart_arg"],
                        ),
                        yes="master",
                        no="end",
                    )
                )
            nodes.extend(
                [
                    _condition(
                        identity="master",
                        summary="主控制器存在？",
                        expression=_raw(
                            key="controller_exists",
                            source=FIELDS["retry_master"],
                        ),
                        yes="request",
                        no="end",
                    ),
                    request(
                        identity="request",
                        slot=RETRY_SLOT,
                        following="end",
                    ),
                    _end(),
                ]
            )
            retry_event(
                callback=callback,
                name=name,
                nodes=nodes,
                extra_evidence=pool_evidence if callback == "enter" else (),
            )
        retry_event(
            callback="complete",
            name="检查力竭后重新蓄力中断是否结束",
            nodes=[
                _condition(
                    identity="retry_set",
                    summary="已重新设置蓄力重试标志？",
                    expression=runtime(
                        key=RETRY_FLAG,
                        source=FIELDS["retry_flag"],
                    ),
                    yes="complete",
                    no="pool",
                ),
                pool_query(
                    callback="complete",
                    yes="active",
                    no="complete",
                ),
                _condition(
                    identity="active",
                    summary="能量枯竭状态仍在生效？",
                    expression=compare(
                        key="context:Conditions.Depletion._State",
                        value=receipt()["enums"]["app.cEnemyActivateValueBase.STATE"][
                            "ACTIVATE"
                        ],
                        source=FIELDS["depletion_state"],
                    ),
                    yes="continue",
                    no="complete",
                ),
                dict(
                    id="complete",
                    kind="return",
                    value=True,
                    returnType="System.Boolean",
                    summary="中断结束",
                ),
                dict(
                    id="continue",
                    kind="return",
                    value=False,
                    returnType="System.Boolean",
                    summary="中断继续",
                ),
            ],
            extra_evidence=(*pool_evidence, METHODS["charge_cancel"]),
        )

    entries = [
        dict(
            kind=kind,
            status="partial",
            label=name,
            table=identity,
            node=next(t["entry"] for t in results if t["tableGuid"] == identity),
            evidence=deepcopy(evidence[method]),
        )
        for kind, name, identity, method in [
            ("combat_enter", "进入 Combat", "combat-enter", METHODS["on_enter"]),
            (
                "resume",
                "从中断返回 Combat",
                "combat-return-interrupt",
                METHODS["on_return_interrupt"],
            ),
            ("resume", "重启 Combat", "combat-restart", METHODS["on_restart"]),
            (
                "combat_update",
                "逐帧更新主表/跳表",
                "combat-scheduler-update",
                METHODS["update"],
            ),
            (
                "combat_update",
                "行为表结束事件分派",
                "combat-dispatch-end",
                METHODS["dispatch_end"],
            ),
            (
                "combat_update",
                "行为表槽变化事件分派",
                "combat-dispatch-change",
                METHODS["dispatch_change"],
            ),
            (
                "combat_update",
                "Combat 已收到行为表结束回调",
                "combat-table-end",
                METHODS["on_table_end"],
            ),
            (
                "combat_update",
                "Combat 已收到槽变化回调",
                "combat-table-change",
                METHODS["on_table_change"],
            ),
            *retry_entries,
        ]
    ]
    scheduler = dict(
        status="partial",
        slotBindings=bindings,
        resourceSelection=selection,
        requestSemantics="request_btable 排队写入待切换字段；dispatchTarget 是调度器之后可能选择的资源入口，不是同步子表调用",
        updateSemantics="跳表优先；跳表管理器有效时该帧不更新主表；恢复请求使用主表保存位置",
        limits=deepcopy(receipt()["limits"]),
        semanticReviewComplete=False,
    )
    if has_retry:
        scheduler["limits"].append(
            "中断 35 独立接收回调并按本次等待策略请求槽 39。取消充能事件仅记录已核实的标志写入，后续处理和中断压栈时机未展开。"
        )
    return dict(tables=results, entryPoints=entries, combatScheduler=scheduler)


def attach_combat_entries(model, monster, metadata, pe, *, resources):
    """Attach verified-source partial shared events to this monster's native graph."""
    verify_sources(metadata, pe)
    additions = build_combat_entries(
        model=model,
        monster=monster,
        resources=resources,
    )
    identities = {t["tableGuid"] for t in model["tables"]}
    if identities & {t["tableGuid"] for t in additions["tables"]}:
        raise ValueError("模型已含共享 Combat 事件，不能重复附加")
    model["localBattleEntry"] = model["entry"]
    model["entry"] = "combat-enter"
    model["tables"].extend(additions["tables"])
    model.setdefault("entryPoints", []).extend(additions["entryPoints"])
    model["combatScheduler"] = additions["combatScheduler"]
    model["semanticReviewComplete"] = False
    return model
