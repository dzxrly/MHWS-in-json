"""Native Wp13 (Light Bowgun) special/weak/ride shell-trigger and scar-child tracer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from iced_x86 import FlowControl, Instruction, Mnemonic, OpKind, Register

from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionSeed
from .pe import PeImage
from .shell_trigger_common import (
    NativeCodeCache,
    ShellGraph,
    parse_enum_pair,
    find_enum_values,
    find_field_offset,
    find_method_va,
    find_method_vas,
    full_reg,
    immediate_operand,
    make_shell_condition,
    method_stem,
    resolve_action_methods,
    written_full_regs,
)

HANDLING_TYPE = "app.cHunterWp13Handling"
GUN_HANDLING_TYPE = "app.cHunterWpGunHandling"
WEAK_AMMO_INFO_TYPE = "app.Wp13Def.cWeakAmmoInfo"
WEAK_AMMO_CHARGE_ENUM = "app.Wp13Def.WEAK_AMMO_CHARGE_TYPE"
WEAPON_GUN_DEF = "app.WeaponGunDef"
SHELL_TYPE_ENUM = "app.WeaponGunDef.SHELL_TYPE"
SCAR_SHELL_COMP = "app.mcShellPlGunWeakPointBlastScar"
CALL_CHILD_BASE = "ace.mcShellCallChildShellBase"
CALL_TYPE = "ace.ShellDef.ShellCallType"
CUSTOM_INDEX = "app.AppShellDef.CUSTOM_INDEX"

EXTRA_TYPES_WP13: set[str] = {
    HANDLING_TYPE,
    GUN_HANDLING_TYPE,
    WEAK_AMMO_INFO_TYPE,
    WEAK_AMMO_CHARGE_ENUM,
    WEAPON_GUN_DEF,
    SHELL_TYPE_ENUM,
    SCAR_SHELL_COMP,
    CALL_CHILD_BASE,
    "app.Weapon",
    "app.WpGunActions.cShootBase",
    "app.WpGunActions.cShootFlyBase",
    "app.Wp13Action.cShootWeakPoint",
    CALL_TYPE,
    CUSTOM_INDEX,
}

_WP13_NAMESPACES = (
    "app.Wp13Action.",
    "app.Wp13SubAction.",
    "app.WpGunActions.",
    "app.WpGunSubActions.",
)
_ALLOWED_AMMO_SHELL_TYPES = frozenset(
    {"WEAK_POINT", "EM_RIDE_FINISH", "SET_BOMB", "CATCH", "WP13_BOOST", "WP13_PARRY"}
)


def _slot(*, records, owner, method, params, returns):
    [(name, _)] = find_method_vas(
        records=records,
        type_name=owner,
        method_name=method,
        params=params,
        returns=returns,
        impl_flags="HasThis",
    )
    return records[owner]["methods"][name]["vtable_index"]


def _dispatch(*, code: list[Instruction], index: int) -> int | None:
    """Return the virtual receiver only when RDX and the vtable load agree."""
    call = code[index]
    if (
        index < 3
        or call.flow_control != FlowControl.INDIRECT_CALL
        or call.memory_index != Register.NONE
    ):
        return None
    table, _, this = code[index - 3 : index]
    if (
        table.mnemonic == Mnemonic.MOV
        and table.op0_register == call.memory_base
        and table.op1_kind == OpKind.MEMORY
        and not table.memory_displacement
        and table.memory_index == Register.NONE
        and this.mnemonic == Mnemonic.MOV
        and this.op0_register == Register.RDX
        and this.op1_register == table.memory_base
        and not written_full_regs(insn=code[index - 2])
        & {table.memory_base, call.memory_base}
    ):
        return table.memory_base
    return None


@dataclass(frozen=True, slots=True)
class ShootPipeline:
    shoot: int
    shell_type_offset: int
    vtable_bias: int
    proof: dict[str, str]


def resolve_shoot_pipeline(*, records, code_cache) -> ShootPipeline:
    offset = find_field_offset(
        records=records,
        type_name=GUN_HANDLING_TYPE,
        field_name="_ActionShellType",
        expected_type="System.Int32",
    )
    shoot = find_method_va(
        records=records,
        type_name=GUN_HANDLING_TYPE,
        method_name="shootShell",
        params=[
            "via.vec3",
            "System.Boolean",
            "System.Int32",
            "System.Boolean",
            "System.Nullable`1<via.vec3>",
            "System.Boolean",
        ],
        returns="ace.ShellBase",
    )
    create = find_method_va(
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
    selector = _slot(
        records=records,
        owner=HANDLING_TYPE,
        method="getShootShellIndex",
        params=[SHELL_TYPE_ENUM],
        returns="System.Int32",
    )
    ammo = _slot(
        records=records,
        owner=HANDLING_TYPE,
        method="getAmmo",
        params=["System.Int32"],
        returns="app.cWeaponGunAmmo",
    )
    # Derive the vtable header from two distinct calls on this same handling.
    # Both take _ActionShellType in R8D. Only the selector returns the index
    # consumed by Weapon.createShell, also in R8D.
    code = code_cache.decode(address=shoot)
    calls = {}
    for i, ins in enumerate(code):
        this = _dispatch(
            code=code,
            index=i,
        )
        if not this or i < 4:
            continue
        arg = code[i - 4]
        if (
            arg.mnemonic == Mnemonic.MOV
            and arg.op0_register == Register.R8D
            and arg.memory_base == this
            and arg.memory_displacement == offset
            and arg.memory_index == Register.NONE
        ):
            calls[i] = (this, ins.memory_displacement)
    matches = []
    for i, (this, disp) in calls.items():
        bias = disp - selector * 8
        if bias < 0 or (this, bias + ammo * 8) not in calls.values():
            continue
        # Follow only paths preserving EAX through the special-ammo tests.
        pending = [i + 1]
        seen = set()
        by_ip = {x.ip: j for j, x in enumerate(code)}
        while pending:
            j = pending.pop()
            if j in seen or j >= len(code):
                continue
            seen.add(j)
            ins = code[j]
            if ins.is_jcc_short_or_near or ins.is_jmp_short_or_near:
                if ins.near_branch_target in by_ip:
                    pending.append(by_ip[ins.near_branch_target])
                if ins.is_jmp_short_or_near:
                    continue
            elif ins.flow_control != FlowControl.NEXT:
                continue
            if Register.RAX in written_full_regs(insn=ins):
                continue
            if (
                ins.mnemonic == Mnemonic.MOV
                and ins.op0_register == Register.R8D
                and ins.op1_register == Register.EAX
                and j + 2 < len(code)
                and code[j + 1].flow_control == FlowControl.NEXT
                and Register.R8 not in written_full_regs(insn=code[j + 1])
                and code[j + 2].is_call_near
                and code[j + 2].near_branch_target == create
            ):
                matches.append((bias, code[i].ip, code[j + 2].ip))
            pending.append(j + 1)
    if len(matches) != 1:
        raise ValueError(
            f"Wp13 shootShell 的 _ActionShellType → getShootShellIndex → Weapon.createShell 路径不唯一 ({len(matches)})"
        )
    bias, selector_call, create_call = matches[0]
    return ShootPipeline(
        shoot=shoot,
        shell_type_offset=offset,
        vtable_bias=bias,
        proof={"selectorCall": hex(selector_call), "createShellCall": hex(create_call)},
    )


def _dictionary(*, code, static):
    """Read the insertion run ending at publication of this exact dictionary."""
    [store] = [
        i
        for i, x in enumerate(code)
        if x.mnemonic == Mnemonic.CMPXCHG
        and x.is_ip_rel_memory_operand
        and x.ip_rel_memory_address == static
    ]
    receiver = code[store].op1_register
    [end] = [
        i
        for i, x in enumerate(code[:store])
        if x.mnemonic == Mnemonic.CMP
        and x.is_ip_rel_memory_operand
        and x.ip_rel_memory_address == static
        and x.op1_register == receiver
    ]
    result = {}
    insert = code[end - 1].near_branch_target
    for i in range(end - 1, -1, -1):
        ins = code[i]
        if not ins.is_call_near:
            if (
                receiver in written_full_regs(insn=ins)
                or ins.flow_control != FlowControl.NEXT
            ):
                break
            continue
        if ins.near_branch_target != insert:
            break
        args = {}
        for x in reversed(code[:i]):
            if x.flow_control != FlowControl.NEXT:
                break
            for reg in written_full_regs(insn=x) & {
                Register.RDX,
                Register.R8,
                Register.R9,
            }:
                if reg in args:
                    continue
                value = None
                if x.mnemonic == Mnemonic.MOV:
                    value = (
                        x.op1_register
                        if reg == Register.RDX
                        else immediate_operand(
                            insn=x,
                            operand=1,
                        )
                    )
                elif x.mnemonic == Mnemonic.XOR and x.op0_register == x.op1_register:
                    value = 0
                args[reg] = value
        if args.get(Register.RDX) != receiver:
            break
        key, value = args.get(Register.R8), args.get(Register.R9)
        if key is None or value is None or key in result:
            raise ValueError(f"Wp13 弹种字典插入参数不唯一 {key} → {value}")
        result[key] = value
    return result


def _selection(*, records, code_cache, values):
    selector = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="getShootShellIndex",
        params=[SHELL_TYPE_ENUM],
        returns="System.Int32",
    )
    code = code_cache.decode(address=selector)
    [lookup] = [
        i
        for i, x in enumerate(code)
        if i >= 2
        and x.is_call_near
        and code[i - 2].mnemonic == Mnemonic.MOV
        and code[i - 2].op0_register == Register.RDX
        and code[i - 2].is_ip_rel_memory_operand
        and code[i - 1].mnemonic == Mnemonic.LEA
        and code[i - 1].op0_register == Register.R9
        and code[i - 1].memory_base == Register.RSP
    ]
    static = code[lookup - 2].ip_rel_memory_address
    cctor = find_method_va(
        records=records,
        type_name=WEAPON_GUN_DEF,
        method_name=".cctor",
        impl_flags=None,
    )
    mapping = _dictionary(
        code=code_cache.decode(
            address=cctor,
            max_bytes=65536,
        ),
        static=static,
    )
    info = find_field_offset(
        records=records,
        type_name=HANDLING_TYPE,
        field_name="_WeakAmmoInfo",
        expected_type=WEAK_AMMO_INFO_TYPE,
    )
    level = find_field_offset(
        records=records,
        type_name=WEAK_AMMO_INFO_TYPE,
        field_name="_CurrentLevel",
        expected_type=WEAK_AMMO_CHARGE_ENUM,
    )
    # TryGetValue(out index) is followed by the WEAK_POINT override.
    # Verify both saved arguments, the out slot, the range and the return register.
    [key] = [
        x.op0_register
        for x in code[:lookup]
        if x.mnemonic == Mnemonic.MOV and x.op1_register == Register.R8D
    ]
    [this] = [
        x.op0_register
        for x in code[:lookup]
        if x.mnemonic == Mnemonic.MOV and x.op1_register == Register.RDX
    ]
    default, test, miss, read, cmp, branch = code[lookup + 1 : lookup + 7]
    if not (
        default.mnemonic == Mnemonic.MOV
        and test.mnemonic == Mnemonic.TEST
        and test.op0_register == test.op1_register == Register.AL
        and miss.mnemonic == Mnemonic.JE
        and miss.near_branch_target == cmp.ip
        and read.mnemonic == Mnemonic.MOV
        and read.memory_base == Register.RSP
        and read.memory_displacement == code[lookup - 1].memory_displacement
        and read.op0_register == default.op0_register
        and cmp.mnemonic == Mnemonic.CMP
        and cmp.op0_register == key
        and immediate_operand(
            insn=cmp,
            operand=1,
        )
        == values["WEAK_POINT"]
        and branch.mnemonic == Mnemonic.JE
    ):
        raise ValueError("Wp13 弹种选择器字典查询与弱点弹分支不一致")
    by_ip = {x.ip: i for i, x in enumerate(code)}
    start = by_ip[branch.near_branch_target]
    parent, load, normalize, bound, skip, add, save = code[start : start + 7]
    if not (
        parent.mnemonic == Mnemonic.MOV
        and parent.memory_base == this
        and parent.memory_displacement == info
        and load.mnemonic == Mnemonic.MOV
        and load.memory_base == parent.op0_register
        and load.memory_displacement == level
        and normalize.mnemonic == Mnemonic.LEA
        and normalize.memory_base == full_reg(reg=load.op0_register)
        and bound.mnemonic == Mnemonic.CMP
        and bound.op0_register == normalize.op0_register
        and skip.mnemonic == Mnemonic.JAE
        and add.mnemonic == Mnemonic.ADD
        and add.op0_register == load.op0_register
        and save.mnemonic == Mnemonic.MOV
        and save.op1_register == add.op0_register
        and save.op0_register == read.op0_register
        and any(
            x.mnemonic == Mnemonic.MOV
            and x.op0_register == Register.EAX
            and x.op1_register == save.op0_register
            for x in code[by_ip[skip.near_branch_target] :]
        )
    ):
        raise ValueError("Wp13 弱点弹蓄力等级与返回下标的数据流变化")
    count = immediate_operand(
        insn=bound,
        operand=1,
    )
    base = immediate_operand(
        insn=add,
        operand=1,
    )
    levels = find_enum_values(
        records=records,
        enum_type=WEAK_AMMO_CHARGE_ENUM,
    )
    charges = {
        int(name[3:]): value + base
        for name, value in levels.items()
        if name.startswith("LV_")
        and ((value + normalize.memory_displacement) & 0xFFFFFFFF) < count
    }
    if (
        not charges
        or len(charges) != count
        or mapping.get(values["WEAK_POINT"]) != charges[min(charges)]
    ):
        raise ValueError(f"Wp13 弱点弹下标与蓄力声明不一致 {charges}")
    return (
        mapping,
        charges,
        {
            "selectorMethod": "getShootShellIndex",
            "selectorAddress": hex(selector),
            "dictRip": hex(static),
        },
    )


def _fires(*, action, methods, code_cache, records, emitters, bias):
    """Start at the effective update, including explicit base calls and virtual shooting."""
    active = resolve_action_methods(
        methods=methods,
        action_class=action.class_name,
        allowed_prefixes=_WP13_NAMESPACES,
    )
    lineage = {
        m.function_address: m
        for owner in methods.lineage(type_name=action.class_name)
        if owner.startswith(_WP13_NAMESPACES)
        for m in methods.target_methods.get(owner, ())
        if method_stem(name=m.method_name)
        in ("doUpdate", "shoot", "shootShell", "createSetBomb")
    }
    pending = [(m, ()) for m in active if method_stem(name=m.method_name) == "doUpdate"]
    virtual = [
        m
        for m in active
        if method_stem(name=m.method_name) == "shootShell" and m.type_name in records
    ]
    found = []
    seen = set()
    while pending:
        method, path = pending.pop()
        if method.function_address in seen:
            continue
        seen.add(method.function_address)
        chain = (*path, f"{method.type_name}.{method.method_name}")
        code = code_cache.decode(address=method.function_address)
        for i, x in enumerate(code):
            if x.is_call_near or x.is_jmp_short_or_near:
                if x.near_branch_target in emitters:
                    found.append((method, x, chain))
                elif x.near_branch_target in lineage:
                    pending.append((lineage[x.near_branch_target], chain))
            elif method.type_name == "app.WpGunActions.cShootBase" and _dispatch(
                code=code,
                index=i,
            ):
                for callee in virtual:
                    slot = _slot(
                        records=records,
                        owner=callee.type_name,
                        method="shootShell",
                        params=[],
                        returns="ace.ShellBase",
                    )
                    if x.memory_displacement == bias + slot * 8:
                        pending.append((callee, chain))
    return found


def _writes(*, code, offset, layer):
    # Inlined setActionShellType writes the typed layer and the action shell
    # consecutively on the same handling. Never accept stack slots or other immediates.
    return [
        x
        for i, x in enumerate(code)
        if i
        and x.mnemonic == Mnemonic.MOV
        and x.op0_kind == OpKind.MEMORY
        and x.memory_displacement == offset
        and x.memory_index == Register.NONE
        and x.memory_base not in (Register.RSP, Register.RBP, Register.NONE)
        and x.op1_kind == OpKind.IMMEDIATE32
        and code[i - 1].mnemonic == Mnemonic.MOV
        and code[i - 1].op0_kind == OpKind.MEMORY
        and code[i - 1].memory_base == x.memory_base
        and code[i - 1].memory_index == Register.NONE
        and code[i - 1].memory_displacement == layer
    ]


def _scar_calls(*, records, code_cache):
    # CUSTOM is a static object, not an enum integer. Match its metadata
    # layout against the complete set of publications in ShellCallType..cctor.
    cctor = find_method_va(
        records=records,
        type_name=CALL_TYPE,
        method_name=".cctor",
        impl_flags=None,
    )
    fields = {
        name: int(field["offset_from_base"], 16)
        for name, field in records[CALL_TYPE]["fields"].items()
        if field["type"] == CALL_TYPE and "Static" in field["flags"]
    }
    stores = {
        x.ip_rel_memory_address
        for x in code_cache.decode(address=cctor)
        if x.mnemonic == Mnemonic.CMPXCHG and x.is_ip_rel_memory_operand
    }
    if not stores or not fields:
        return None
    base = min(stores) - min(fields.values())
    if {base + n for n in fields.values()} != stores:
        return None
    custom = base + fields["CUSTOM"]
    hit = find_method_va(
        records=records,
        type_name=SCAR_SHELL_COMP,
        method_name="evAttackHitPost",
        params=["app.HitInfo"],
        returns="System.Void",
    )
    scar = find_method_va(
        records=records,
        type_name=SCAR_SHELL_COMP,
        method_name="breakScar",
        returns="System.Void",
    )
    create = find_method_va(
        records=records,
        type_name=CALL_CHILD_BASE,
        method_name="createAllChildShells",
        params=[CALL_TYPE, "ace.cShellShootingInfoBase"],
        returns="System.Void",
    )
    if not any(
        (x.is_call_near or x.is_jmp_short_or_near) and x.near_branch_target == scar
        for x in code_cache.decode(address=hit)
    ):
        return None
    code = code_cache.decode(address=scar)
    calls = []
    for i, x in enumerate(code):
        if not x.is_call_near or x.near_branch_target != create:
            continue
        for arg in reversed(code[:i]):
            if arg.flow_control != FlowControl.NEXT:
                break
            if Register.R8 in written_full_regs(insn=arg):
                if (
                    arg.mnemonic == Mnemonic.MOV
                    and arg.op0_register == Register.R8
                    and arg.is_ip_rel_memory_operand
                    and arg.ip_rel_memory_address == custom
                ):
                    calls.append(hex(x.ip))
                break
        if not calls or calls[-1] != hex(x.ip):
            return None
    if not calls:
        return None
    return {
        "component": SCAR_SHELL_COMP,
        "hitPost": hex(hit),
        "breakScar": hex(scar),
        "createAllChildShells": hex(create),
        "callType": "CUSTOM",
        "calls": calls,
    }


def scan_wp13(
    *,
    image: PeImage,
    code_cache: NativeCodeCache,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    actions: list[ActionSeed],
    graph: ShellGraph,
    pipeline: ShootPipeline,
) -> list[dict[str, Any]]:
    selected = [a for a in actions if a.scope == "Wp13"]
    if not selected:
        return []
    values = find_enum_values(
        records=records,
        enum_type=SHELL_TYPE_ENUM,
    )
    special = {
        values[name]: name for name in _ALLOWED_AMMO_SHELL_TYPES if name in values
    }
    offset = pipeline.shell_type_offset
    shoot = pipeline.shoot
    layer = find_field_offset(
        records=records,
        type_name=GUN_HANDLING_TYPE,
        field_name="_ActionShellTypeLayer",
        expected_type="app.AppActionDef.LAYER",
    )
    mapping, charges, selector = _selection(
        records=records,
        code_cache=code_cache,
        values=values,
    )
    delay = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="createRideDelayShell",
        params=[],
        returns="ace.ShellBase",
    )
    emitters = {shoot: "shootShell", delay: "createRideDelayShell"}
    boost = find_method_va(
        records=records,
        type_name=HANDLING_TYPE,
        method_name="shootShellBoost",
        params=["via.vec3"],
        returns="ace.ShellBase",
        required=False,
    )
    if boost is not None:
        boost_code = code_cache.decode(address=boost)
        if sum(
            x.is_call_near and x.near_branch_target == shoot for x in boost_code
        ) != 1 or any(
            x.op0_kind == OpKind.MEMORY and x.memory_displacement == offset
            for x in boost_code
        ):
            raise ValueError("Wp13 shootShellBoost 未直接沿用原始弹种发射")
        emitters[boost] = "shootShellBoost"
    delay_code = code_cache.decode(address=delay)
    delay_writes = _writes(
        code=delay_code,
        offset=offset,
        layer=layer,
    )
    delay_shots = [
        x.ip for x in delay_code if x.is_call_near and x.near_branch_target == shoot
    ]
    scar = _scar_calls(
        records=records,
        code_cache=code_cache,
    )
    indices = find_enum_values(
        records=records,
        enum_type=CUSTOM_INDEX,
    )
    output = []
    for action in selected:
        enters = [
            m
            for m in methods.target_methods.get(action.class_name, ())
            if method_stem(name=m.method_name) == "doEnter"
        ]
        # A tail jump into base.doEnter is an explicit invocation. An
        # overridden ancestor with no such transfer contributes no writes.
        entered = {m.function_address: m for m in enters}
        for owner in methods.lineage(type_name=action.class_name)[1:]:
            if not owner.startswith(_WP13_NAMESPACES):
                break
            for m in methods.target_methods.get(owner, ()):
                if method_stem(name=m.method_name) == "doEnter" and any(
                    x.is_jmp_short_or_near
                    and x.near_branch_target == m.function_address
                    for parent in entered.values()
                    for x in code_cache.decode(address=parent.function_address)
                ):
                    entered[m.function_address] = m
        writes = [
            x
            for m in entered.values()
            for x in _writes(
                code=code_cache.decode(address=m.function_address),
                offset=offset,
                layer=layer,
            )
        ]
        candidates = {x.immediate32 for x in writes if x.immediate32 in special}
        if not candidates:
            continue
        calls = _fires(
            action=action,
            methods=methods,
            code_cache=code_cache,
            records=records,
            emitters=emitters,
            bias=pipeline.vtable_bias,
        )
        if not calls and len(entered) > 1:
            continue
        # Multiple sites are alternatives only if they have the same
        # producer and emitter. A normal/boost split needs its own guard.
        destinations = {(m.function_address, x.near_branch_target) for m, x, _ in calls}
        for value in sorted(candidates):
            name = special[value]
            levels = charges if name == "WEAK_POINT" else {None: mapping[value]}
            for level, index in levels.items():
                entry = graph.entry_by_index(
                    source_scope="Wp13",
                    entry_index=index,
                )
                if entry is None:
                    raise ValueError(f"Wp13 {name} 选择了不存在的弹体下标 {index}")
                if len(enters) != 1 or len(writes) != 1 or len(destinations) != 1:
                    output.append(
                        dict(
                            entry=entry,
                            reason=f"wp13_unverified_shot:{action.class_name}:{name}",
                        )
                    )
                    continue
                method, call, chain = calls[0]
                if (call.near_branch_target == boost) != (name == "WP13_BOOST"):
                    output.append(
                        dict(
                            entry=entry,
                            reason=f"wp13_unverified_boost:{action.class_name}:{name}",
                        )
                    )
                    continue
                riding = call.near_branch_target == delay
                if riding != (name == "EM_RIDE_FINISH") or (
                    riding
                    and not (
                        len(delay_writes) == len(delay_shots) == 1
                        and delay_writes[0].immediate32 == value
                        and delay_writes[0].ip < delay_shots[0]
                    )
                ):
                    raise ValueError(f"{action.class_name} 骑乘终结弹种或发射入口变化")
                evidence = {
                    "handling": HANDLING_TYPE,
                    "actionShellTypeWrite": hex(writes[0].ip),
                    "actionMethod": method.method_name,
                    "declaringType": method.type_name,
                    "callChain": list(chain),
                    "call": hex(call.ip),
                    "emitterMethod": emitters[call.near_branch_target],
                    "emitterAddress": hex(call.near_branch_target),
                    "shellTypeName": name,
                    "shellTypeValue": value,
                    "parentEntryIndex": index,
                    "parentFixedName": entry.fixed_name,
                    **pipeline.proof,
                    **selector,
                }
                if len(calls) > 1:
                    evidence["calls"] = [hex(x.ip) for _, x, _ in calls]
                if riding:
                    evidence.update(
                        delayWrite=hex(delay_writes[0].ip),
                        delayShot=hex(delay_shots[0]),
                    )
                _emit(
                    action=action,
                    entry=entry,
                    graph=graph,
                    shell_type=name,
                    level=level,
                    trigger="delay_shoot" if riding else "shoot",
                    phase="parent",
                    requires=["riding_finish"] if riding else [],
                    proof=evidence,
                    scar=scar,
                    indices=indices,
                    output=output,
                    visited=set(),
                )
    return output


_HIT_ORIGIN = {
    "enemy_hit": ("parent_hit_enemy", "blast"),
    "obj_hit": ("parent_hit_object", "blast"),
    "ground_hit": ("parent_hit_ground", "ground_blast"),
    "wall_hit": ("parent_hit_wall", "wall_blast"),
    "terrain_hit": ("parent_hit_terrain", "blast"),
}


def _emit(
    *,
    action,
    entry,
    graph,
    shell_type,
    level,
    trigger,
    phase,
    requires,
    proof,
    scar,
    indices,
    output,
    visited,
    lifetime=None,
):
    if entry.shell_name_hash in visited:
        raise ValueError(f"Wp13 子弹体循环 {entry.fixed_name}")
    info = graph.main_param_info(entry=entry)
    _, gun_type = parse_enum_pair(
        value=entry.mini_param(
            class_name="app.cShellminiParamPlGun",
            field_name="_ShellType",
        )
    )
    limits = graph.attack_param_limits(entry=entry)
    if limits is not None:
        if phase != "parent":
            if gun_type == "WEAK_POINT_BLAST_SCAR":
                phase = "scar_trigger"
            elif limits.is_raw_scar_limit or limits.is_weak_point_limit:
                phase = "scar_hit"
        condition = make_shell_condition(
            trigger=trigger,
            phase=phase,
            shell_type=shell_type,
            charge_level=level,
            requires=[*requires, *limits.condition_tokens()],
            lifetime_seconds=lifetime,
        )
        output.append(
            dict(
                action=action,
                entry=entry,
                conditions=[condition],
                confidence="derived" if trigger == "scar_break" else "proven",
                evidence={
                    **proof,
                    "rcolLimits": {
                        "battleRidingAttackType": limits.battle_riding_attack_type,
                        "isRawScarLimit": limits.is_raw_scar_limit,
                        "isWeakPointLimit": limits.is_weak_point_limit,
                    },
                },
            )
        )
    for link in info.child_links:
        child = graph.resolve_child_hash(
            source_scope="Wp13",
            child_hash=link.child_hash,
            origin=f"Wp13[{entry.entry_index}]{entry.fixed_name}",
        )
        child_proof = {
            **proof,
            "viaEntryIndex": entry.entry_index,
            "viaFixedName": entry.fixed_name,
            "childTrigger": link.mini_param_type,
            "childHash": link.child_hash,
            "childEntryIndex": child.entry_index,
            "childFixedName": child.fixed_name,
        }
        kind = link.trigger_kind
        gates = requires
        if kind == "custom":
            # breakScar calls createAllChildShells(CUSTOM), without an index
            # argument. Only bind a sole configured custom child. The PFB exposes
            # AppShell, so assignment to the specialised component is inferred.
            if not (
                scar
                and gun_type == "WEAK_POINT_BLAST_SCAR"
                and sum(x.trigger_kind == "custom" for x in info.child_links) == 1
                and link.custom_index_name in indices
                and indices[link.custom_index_name] == link.custom_index
            ):
                output.append(
                    dict(
                        reason=f"wp13_custom_child_without_verified_caller:{entry.fixed_name}->{child.fixed_name}",
                        entry=child,
                        evidence=child_proof,
                    )
                )
                continue
            child_proof.update(
                customIndex=link.custom_index_name,
                scarBreakProof=scar,
                parentTrigger=trigger,
            )
            kind, child_phase = "scar_break", "scar_hit"
        elif kind in _HIT_ORIGIN:
            origin, child_phase = _HIT_ORIGIN[kind]
            gates = [*requires, origin]
        elif kind == "lifespan" and info.life_sec is not None:
            child_phase = "blast"
        else:
            output.append(
                dict(
                    reason=f"wp13_unverified_child:{kind}:{entry.fixed_name}->{child.fixed_name}",
                    entry=child,
                    evidence=child_proof,
                )
            )
            continue
        _emit(
            action=action,
            entry=child,
            graph=graph,
            shell_type=shell_type,
            level=level,
            trigger=kind,
            phase=child_phase,
            requires=gates,
            proof=child_proof,
            scar=scar,
            indices=indices,
            output=output,
            visited=visited | {entry.shell_name_hash},
            lifetime=info.life_sec if kind == "lifespan" else None,
        )
