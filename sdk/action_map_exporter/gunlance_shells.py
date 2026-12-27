"""Native gunlance firing paths, including inherited actions and deferred shots."""

from __future__ import annotations

from functools import cache
from itertools import pairwise
from pathlib import Path

from iced_x86 import Code, Decoder, FlowControl, Mnemonic, Register as R, RegisterExt

from . import gunlance_selectors as selectors
from .gunlance_selectors import (
    HANDLING,
    HUNTER,
    SHELL_TYPE,
    SHOOT_MODE,
    literals,
    offset,
    saved,
)
from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionSeed
from .pe import PeImage
from .scanners import _function_length, _IMMEDIATE_KINDS
from .shared.native_validation import _method, _stem
from .shell_trigger_common import (
    CALL_CHILD_BASE,
    CALL_TYPE,
    find_method_va,
    make_shell_condition,
    shell_call_types,
    written_full_regs,
)
from .shells import ShellCatalog

_INFO = "app.Wp07Def.cShellTypeInfo"
_PARAM = "app.user_data.Wp07ActionParam"
_BURST = "app.Wp07Def.cFullBurstInfo"
_FLAGS = "ace.cSafeContinueFlagGroup"
_CONTINUE = "app.WeaponDef.CONTINUE_FLAG"
_PARRY = "WP07_FULLBURST_PARRY"
_BOOL = "System.Boolean"
_INT = "System.Int32"

EXTRA_TYPES: set[str] = selectors.EXTRA_TYPES | {
    CALL_CHILD_BASE,
    CALL_TYPE,
    "app.mcShellColHit",
    "app.AppShell",
    "app.cShellminiParamCallEnemyHitChildShell",
    "app.cShellminiParamCallLifespanChildShell",
    "app.Weapon",
    _INFO,
    _PARAM,
    _FLAGS,
    _CONTINUE,
    "app.cHunterActionBase",
}


def _target(*, records, name, owner=HANDLING, args=(), returns="System.Void"):
    return _method(
        records=records,
        identity=dict(
            type=owner,
            method=name,
            parameters=list(args),
            parameterModifiers=[None] * len(args),
            returns=returns,
            implFlags="HasThis",
        ),
    )


def _one(*, items, label):
    values = list(items)
    if len(values) != 1:
        raise ValueError(f"Wp07 {label} 应唯一，实际命中 {len(values)} 项")
    return values[0]


def _sites(*, code, target):
    return [
        n
        for n, i in enumerate(code)
        if i.is_call_near and i.near_branch_target == target
    ]


def _pile_trigger(*, records, code_cache, link, owner, method):
    # The mini-param constructor and the caller must use the same ShellCallType.
    kind = link.trigger_kind.upper()
    slot = shell_call_types(
        records=records,
        code_cache=code_cache,
    ).get(kind)
    ctor = _target(
        records=records,
        owner=link.mini_param_type,
        name=".ctor",
    )
    if not any(
        i.code == Code.MOV_R64_RM64
        and i.is_ip_rel_memory_operand
        and i.ip_rel_memory_address == slot
        for i in code_cache.decode(address=ctor)
    ):
        raise ValueError(f"{link.mini_param_type} 未引用 ShellCallType.{kind}")
    create = _target(
        records=records,
        owner=CALL_CHILD_BASE,
        name="createAllChildShells",
        args=(CALL_TYPE, "ace.cShellShootingInfoBase"),
    )
    caller = find_method_va(
        records=records,
        type_name=owner,
        method_name=method,
    )
    code = code_cache.decode(address=caller)
    calls = []
    for index, insn in enumerate(code):
        if (
            not (insn.is_call_near or insn.is_jmp_short_or_near)
            or insn.near_branch_target != create
        ):
            continue
        for arg in reversed(code[:index]):
            if arg.flow_control != FlowControl.NEXT:
                break
            if R.R8 in written_full_regs(insn=arg):
                if (
                    arg.code == Code.MOV_R64_RM64
                    and arg.op0_register == R.R8
                    and arg.is_ip_rel_memory_operand
                    and arg.ip_rel_memory_address == slot
                ):
                    calls.append(hex(insn.ip))
                break
    return dict(
        callType=kind,
        caller=f"{owner}.{method}",
        call=_one(
            items=calls,
            label=f"{method} {kind}",
        ),
        createAllChildShells=hex(create),
        childTrigger=link.mini_param_type,
        childHash=link.child_hash,
    )


def pile_children(*, direct_paths, graph, records, code_cache):
    """Follow the two automatic Wyrmstake stages only from a direct emission."""
    for path in direct_paths:
        parent = path["entry"]
        if (
            "reason" in path
            or parent.source_scope != "Wp07"
            or parent.ammo_type_name != "PILE"
        ):
            continue
        steps = []
        for trigger, owner, method, shell_type, phase in (
            (
                "enemy_hit",
                "app.mcShellColHit",
                "callChildShellOnEvAttackPost",
                "PILE_CONST",
                "child",
            ),
            ("lifespan", "app.AppShell", "doOnLifeEnd", "PILE_BLAST", "blast"),
        ):
            info = graph.main_param_info(entry=parent)
            link = _one(
                items=info.child_links,
                label=info.path,
            )
            child = graph.resolve_child_hash(
                source_scope=parent.source_scope,
                child_hash=link.child_hash,
                origin=info.path,
            )
            limits = graph.attack_param_limits(entry=child)
            if (
                link.trigger_kind != trigger
                or child.target_scope != parent.source_scope
                or child.ammo_type_name != shell_type
                or limits is None
                or limits.battle_riding_attack_type != "NONE"
                or limits.condition_tokens()
                or (trigger == "lifespan" and info.life_sec is None)
            ):
                raise ValueError(
                    f"{info.path} 龙杭派生条件变化，需复核 {child.main_param_path}"
                )
            step = _pile_trigger(
                records=records,
                code_cache=code_cache,
                link=link,
                owner=owner,
                method=method,
            )
            steps.append(
                dict(
                    **step,
                    viaEntryIndex=parent.entry_index,
                    viaMainParam=info.path,
                    childEntryIndex=child.entry_index,
                )
            )
            yield dict(
                action=path["action"],
                entry=child,
                confidence="derived",
                conditions=[
                    make_shell_condition(
                        trigger=trigger,
                        phase=phase,
                        shell_type=shell_type,
                        requires=["parent_hit_enemy"],
                        lifetime_seconds=(
                            info.life_sec if trigger == "lifespan" else None
                        ),
                    )
                ],
                evidence={**path["evidence"], "childSteps": list(steps)},
            )
            parent = child


def _trigger(*, records, setter, dispatcher, field, update):
    """Tie a request to the exact handling flag tested by the update loop."""
    slot = offset(
        records=records,
        owner=HANDLING,
        name=field,
        expected=_BOOL,
    )
    this = saved(
        code=setter,
        source=R.RDX,
    )
    write = _one(
        items=(
            i
            for i in setter
            if i.code == Code.MOV_RM8_IMM8
            and i.memory_base in (this, R.RDX)
            and i.memory_displacement == slot
            and i.immediate8 == 1
        ),
        label=field,
    )
    owner = saved(
        code=dispatcher,
        source=R.RDX,
    )
    gate = _one(
        items=(
            n
            for n, i in enumerate(dispatcher)
            if i.code == Code.CMP_RM8_IMM8
            and i.memory_base == owner
            and i.memory_displacement == slot
            and i.immediate8 == 0
        ),
        label=field,
    )
    branch = dispatcher[gate + 1]
    call = _one(
        items=_sites(
            code=dispatcher,
            target=update,
        ),
        label=field,
    )
    if not (
        dispatcher[call - 1].op0_register == R.RDX
        and dispatcher[call - 1].op1_register == owner
        and (
            (
                branch.mnemonic == Mnemonic.JE
                and branch.near_branch_target == dispatcher[call].next_ip
                and gate + 4 == call
            )
            or (
                branch.mnemonic == Mnemonic.JNE
                and branch.near_branch_target == dispatcher[call - 2].ip
            )
        )
    ):
        raise ValueError(f"Wp07 {field} 延迟发射分支变化")
    return dict(
        field=field,
        offset=slot,
        write=hex(write.ip),
        test=hex(dispatcher[gate].ip),
        dispatcher=hex(dispatcher[0].ip),
        call=hex(dispatcher[call].ip),
    )


def _burst_requests(*, records, decode, setup):
    """Discover request wrappers by the actual data passed to setupFullBurst."""
    getter = _target(
        records=records,
        owner=_PARAM,
        name="getShellTypeInfo",
        args=(SHELL_TYPE,),
        returns=_INFO,
    )
    fields = {
        offset(
            records=records,
            owner=_INFO,
            name=name,
            expected=_BURST,
        ): name
        for name, f in records[_INFO]["fields"].items()
        if f["type"] == _BURST
    }
    shell = offset(
        records=records,
        owner=HANDLING,
        name="_ShellType",
        expected=SHELL_TYPE,
    )
    for key, method in records[HANDLING]["methods"].items():
        name = _stem(name=key)
        if not name.startswith("request") or method.get("params"):
            continue
        address = _target(
            records=records,
            name=name,
        )
        code = decode(address)
        for call in _sites(
            code=code,
            target=setup,
        ):
            get = _one(
                items=_sites(
                    code=code,
                    target=getter,
                ),
                label=name,
            )
            arg, read = code[get - 1], code[get + 1]
            if not (
                arg.op0_register == R.R8D
                and arg.memory_base
                == saved(
                    code=code,
                    source=R.RDX,
                )
                and arg.memory_displacement == shell
                and read.op0_register == R.R8
                and read.memory_base == R.RAX
                and read.memory_displacement in fields
                and get < call
                and not any(
                    selectors._writes(
                        i=i,
                        register=R.R8,
                    )
                    for i in code[get + 2 : call]
                )
            ):
                raise ValueError(f"Wp07 {name} 全弹发射参数变化")
            yield address, name, dict(
                info=fields[read.memory_displacement],
                infoRead=hex(read.ip),
                setupCall=hex(code[call].ip),
                setup=hex(setup),
            )


def _parry_flag(*, records, code, method, before):
    """Require the same hunter weapon flag at both ends of a parry request."""
    target = _target(
        records=records,
        owner=_FLAGS,
        name=method,
        args=("System.UInt32",),
        returns=_BOOL,
    )
    group = offset(
        records=records,
        owner=HUNTER,
        name="_HunterWeaponFlag",
        expected=_FLAGS,
    )
    flag = literals(
        records=records,
        owner=_CONTINUE,
    )[_PARRY]
    positions = [
        n
        for n in _sites(
            code=code,
            target=target,
        )
        if n < before
        and code[n - 1].code == Code.MOV_R32_IMM32
        and code[n - 1].op0_register == R.R8D
        and code[n - 1].immediate32 == flag
    ]
    if not positions:
        return None
    site = _one(
        items=positions,
        label=_PARRY,
    )
    owner, name = (
        ("app.cHunterActionBase", "<Chara>k__BackingField")
        if method == "on"
        else (selectors.WEAPON_BASE, "<Hunter>k__BackingField")
    )
    hunter = offset(
        records=records,
        owner=owner,
        name=name,
        expected=HUNTER,
    )
    load, read = code[site - 4 : site - 2]
    if not (
        load.memory_displacement == hunter
        and load.memory_base
        == saved(
            code=code,
            source=R.RDX,
        )
        and read.memory_base == load.op0_register
        and read.op0_register == R.RDX
        and read.memory_displacement == group
    ):
        raise ValueError(f"Wp07 {_PARRY} 标志来源变化")
    return site


def _bursts(*, records, code, loads, create, caller, call):
    if _PARRY not in records[_CONTINUE]["fields"]:
        (start,) = loads
        yield start, "burst", {}
        return
    test = _parry_flag(
        records=records,
        code=code,
        method="check",
        before=len(code),
    )
    if test is None:
        raise ValueError("Wp07 全弹分支未找到相杀标志检查")
    cmp, branch = code[test + 1 : test + 3]
    normal, special = branch.next_ip, branch.near_branch_target
    if not (
        cmp.mnemonic == Mnemonic.TEST
        and cmp.op0_register == cmp.op1_register == R.AL
        and branch.mnemonic == Mnemonic.JNE
        and set(loads) == {normal, special}
    ):
        raise ValueError("Wp07 全弹分支选择变化")
    enabled = _parry_flag(
        records=records,
        code=caller,
        method="on",
        before=call,
    )
    evidence = dict(
        flag=_PARRY,
        flagCheck=hex(code[test].ip),
    )
    if enabled is None:
        yield normal, "burst", evidence
        return
    evidence["flagSet"] = hex(caller[enabled].ip)
    # The taken arm emits once, adds heat and jumps back to the common shot.
    emit = _one(
        items=(
            n
            for n in _sites(
                code=code,
                target=create,
            )
            if code[n].ip >= special
        ),
        label=_PARRY,
    )
    back = _one(
        items=(
            i
            for i in code[emit + 1 :]
            if i.is_jmp_short_or_near and i.near_branch_target == normal
        ),
        label=_PARRY,
    )
    yield special, "parry", evidence
    yield normal, "after_parry", dict(
        evidence,
        resume=hex(back.ip),
    )


def _shoot(*, records, code, caller, call, mode_type, loads):
    argument = caller[call - 1]
    if argument.code == Code.MOV_R32_IMM32 and argument.op0_register == R.R8D:
        value = argument.immediate32
    elif (
        argument.mnemonic == Mnemonic.XOR
        and argument.op0_register == argument.op1_register == R.R8D
    ):
        value = 0
    else:
        raise ValueError(f"Wp07 射击参数变化 {argument.ip:#x}")
    source = saved(
        code=code,
        source=R.R8D,
    )
    if mode_type == _BOOL:
        (start,) = loads
        # The false arm is selected by TEST on the saved byte, not by the
        # first immediate assigned to R8D (that one belongs to charged fire).
        test = _one(
            items=(
                i
                for i, move in pairwise(code)
                if i.ip > start
                and i.mnemonic == Mnemonic.TEST
                and i.op0_register == i.op1_register
                and RegisterExt.full_register(register=i.op0_register)
                == RegisterExt.full_register(register=source)
                and move.code == Code.CMOVE_R32_RM32
                and move.op0_register == R.R8D
            ),
            label="shootShell Boolean",
        )
        return start, "CHARGE_SHOOT" if value else "BASIC_SHOOT", value, test.ip
    mode = _one(
        items=(
            k
            for k, v in literals(
                records=records,
                owner=SHOOT_MODE,
            ).items()
            if v == value
        ),
        label=SHOOT_MODE,
    )
    start, test = _one(
        items=(
            (code[n + 1].next_ip, i.ip)
            for n, i in enumerate(code)
            if i.mnemonic == Mnemonic.CMP
            and i.op0_register == source
            and i.op1_kind in _IMMEDIATE_KINDS
            and i.immediate(1) == value
            and code[n + 1].mnemonic == Mnemonic.JNE
            and code[n + 1].next_ip in loads
        ),
        label=mode,
    )
    return start, mode, value, test


def scan(
    *,
    image: PeImage,
    methods: Il2CppMethodCatalog,
    records: dict,
    actions: list[ActionSeed],
    shells: ShellCatalog,
    natives_directory: Path,
) -> list[dict]:
    """Return a source per action class and physical shell list entry."""
    entries = {e.entry_index: e for e in shells.entries if e.source_scope == "Wp07"}
    if not entries:
        return []

    @cache
    def decode(address):
        raw = image.read_function_bytes(
            virtual_address=address,
            requested_length=_function_length(
                addresses=methods.function_addresses,
                address=address,
                maximum=65536,
            ),
        )
        code = []
        for i in Decoder(
            bitness=64,
            data=raw,
            ip=address,
        ):
            if i.is_invalid or i.mnemonic == Mnemonic.INT3:
                break
            code.append(i)
        return code

    def signature(name):
        return _one(
            items=(
                tuple(p["type"] for p in m.get("params", ()))
                for k, m in records[HANDLING]["methods"].items()
                if _stem(name=k) == name
            ),
            label=name,
        )

    create = _target(
        records=records,
        owner="app.Weapon",
        name="createShell",
        args=(_INT, "app.cShellShootingInfo", "System.Action`1<ace.ShellBase>"),
        returns="ace.ShellBase",
    )
    (mode_type,) = signature(name="shootShell")
    charge_args = signature(name="requestChargeShot")
    burst_args = signature(name="setupFullBurst")
    if (
        mode_type not in (_BOOL, SHOOT_MODE)
        or charge_args not in ((_INT,), (_INT, _BOOL))
        or burst_args not in ((_BURST,), (_BURST, _BOOL))
    ):
        raise ValueError("Wp07 炮击请求签名变化")
    shoot = _target(
        records=records,
        name="shootShell",
        args=(mode_type,),
    )
    fire = _target(
        records=records,
        name="shootRyuugekiShell",
    )
    charge = _target(
        records=records,
        name="requestChargeShot",
        args=charge_args,
    )
    child = _target(
        records=records,
        name="updateChargeShot",
    )
    setup = _target(
        records=records,
        name="setupFullBurst",
        args=burst_args,
    )
    burst = _target(
        records=records,
        name="updateFullBurst",
    )
    dispatcher = decode(
        address=_target(
            records=records,
            name="doUpdate",
        )
    )
    deferred = _trigger(
        records=records,
        setter=decode(address=charge),
        dispatcher=dispatcher,
        field="_IsTriggerChargeShot",
        update=child,
    )
    armed = _trigger(
        records=records,
        setter=decode(address=setup),
        dispatcher=dispatcher,
        field="_IsTriggerFullBurst",
        update=burst,
    )
    requests = {
        shoot: ("shootShell", {}),
        fire: ("shootRyuugekiShell", {}),
        charge: ("requestChargeShot", {}),
    }
    for address, name, info in _burst_requests(
        records=records,
        decode=decode,
        setup=setup,
    ):
        requests[address] = name, info

    @cache
    def loads(address):
        code = decode(address=address)
        this = saved(
            code=code,
            source=R.RDX,
        )
        field = offset(
            records=records,
            owner=HANDLING,
            name="_ShellType",
            expected=SHELL_TYPE,
        )
        return tuple(
            i.ip
            for i in code
            if i.code == Code.MOV_R32_RM32
            and i.op0_register == R.EAX
            and i.memory_base == this
            and i.memory_displacement == field
        )

    @cache
    def selected(address, start, mode):
        return list(
            selectors.resolve(
                records=records,
                code=decode(address=address),
                start=start,
                create=create,
                mode=mode,
                entries=entries,
            )
        )

    def paths(*, target, caller, call):
        if target == shoot:
            start, mode, value, test = _shoot(
                records=records,
                code=decode(address=shoot),
                caller=caller,
                call=call,
                mode_type=mode_type,
                loads=loads(address=shoot),
            )
            yield shoot, start, value, dict(
                trigger="shoot",
                mode=mode,
            ), dict(
                modeType=mode_type,
                modeValue=value,
                modeArgument=hex(caller[call - 1].ip),
                modeTest=hex(test),
            )
        elif target == fire:
            (start,) = loads(address=fire)
            yield fire, start, None, dict(trigger="ryuugeki"), {}
        elif target == charge:
            for address, phase, gate in (
                (charge, "initial", {}),
                (child, "follow_up", {"deferred": deferred}),
            ):
                groups, switch = selectors.attribute_paths(
                    image=image,
                    records=records,
                    code=decode(address=address),
                    loads=loads(address=address),
                )
                for start, attributes in groups.items():
                    condition = dict(
                        trigger="charge_shot",
                        phase=phase,
                    )
                    if attributes:
                        condition["requires"] = {"weaponAttribute": attributes}
                    yield address, start, None, condition, {**gate, **switch}
        else:
            for start, phase, flag in _bursts(
                records=records,
                code=decode(address=burst),
                loads=loads(address=burst),
                create=create,
                caller=caller,
                call=call,
            ):
                condition = dict(
                    trigger="full_burst",
                    phase=phase,
                )
                if flag:
                    condition["requires" if "flagSet" in flag else "excluded"] = {
                        "fullBurstParry": True
                    }
                yield burst, start, None, condition, {"deferred": armed, **flag}

    rows = []
    for action in actions:
        if action.scope != "Wp07":
            continue
        owner = action.class_name
        own = methods.target_methods.get(owner, [])
        inherited = methods.inherited_methods(
            type_name=owner,
            namespace_prefix=owner.rpartition(".")[0] + ".",
        )
        for method in [*own, *inherited]:
            if _stem(name=method.method_name) != "doUpdate":
                continue
            caller = decode(address=method.function_address)
            for call, i in enumerate(caller):
                if not i.is_call_near or i.near_branch_target not in requests:
                    continue
                target = i.near_branch_target
                name, setup_info = requests[target]
                source = dict(
                    declaringType=method.type_name,
                    method=method.method_name,
                    function=hex(method.function_address),
                    call=hex(i.ip),
                    handling=HANDLING,
                    request=name,
                    requestAddress=hex(target),
                    **setup_info,
                )
                for address, start, mode, condition, gate in paths(
                    target=target,
                    caller=caller,
                    call=call,
                ):
                    for shell_type, entry, selection in selected(
                        address=address,
                        start=start,
                        mode=mode,
                    ):
                        rows.append(
                            dict(
                                action=action,
                                entry=entry,
                                conditions=[
                                    {
                                        "kind": "shell_path",
                                        "shellType": shell_type,
                                        **condition,
                                    }
                                ],
                                evidence={
                                    **source,
                                    **gate,
                                    "emitter": hex(address),
                                    "emitterMethod": (
                                        "updateChargeShot"
                                        if address == child
                                        else (
                                            "updateFullBurst"
                                            if address == burst
                                            else name
                                        )
                                    ),
                                    **selection,
                                },
                            )
                        )
    return rows
