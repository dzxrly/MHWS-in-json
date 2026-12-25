"""Follow Wp07 shell selectors from the handling instance to createShell's R8D."""

from __future__ import annotations

import struct

from iced_x86 import Code, FlowControl, Mnemonic, OpKind, Register as R, RegisterExt

from .motion_fields import _WRITES
from .scanners import _IMMEDIATE_KINDS, _INSTRUCTION_INFO

HANDLING = "app.cHunterWp07Handling"
SHELL_TYPE = "app.Wp07Def.SHELL_TYPE"
SHOOT_MODE = "app.Wp07Def.SHOOT_MODE"
ATTRIBUTE = "app.WeaponDef.ATTR"
HUNTER = "app.HunterCharacter"
WEAPON_BASE = "app.cHunterWeaponHandlingBase"
EXTRA_TYPES = {
    HANDLING,
    SHELL_TYPE,
    SHOOT_MODE,
    ATTRIBUTE,
    HUNTER,
    WEAPON_BASE,
    "app.Wp07Shell.FixedID",
    "app.cHunterContext",
    "app.cHunterStatus",
    "app.cHunterAttackPower",
}


def offset(*, records, owner, name, expected):
    field = records[owner]["fields"][name]
    if field["type"] != expected or "Static" in field["flags"]:
        raise ValueError(f"Wp07 实例字段变化 {owner}.{name}")
    return int(
        field["offset_from_base"],
        base=16,
    )


def _writes(*, i, register):
    return any(
        reg.access in _WRITES
        and RegisterExt.full_register(register=reg.register) == register
        for reg in _INSTRUCTION_INFO.info(instruction=i).used_registers()
    )


def literals(*, records, owner):
    return {
        name: field["default"]
        for name, field in records[owner]["fields"].items()
        if field["type"] == owner and "Literal" in field["flags"]
    }


def saved(*, code, source):
    """Follow a parameter copied to a callee-saved register in the prologue."""
    for i in code:
        if i.flow_control not in (
            FlowControl.NEXT,
            FlowControl.CONDITIONAL_BRANCH,
        ) or _writes(
            i=i,
            register=RegisterExt.full_register(register=source),
        ):
            break
        if (
            i.mnemonic == Mnemonic.MOV
            and i.op1_register == source
            and i.op0_kind == OpKind.REGISTER
        ):
            return i.op0_register
    raise ValueError(f"Wp07 参数保存位置变化 {code[0].ip:#x}")


def _constant(*, prior, register):
    # The compiler may hoist a selector constant or a RIP-relative table
    # address out of the delayed-shot loop.
    for i in reversed(prior):
        if not _writes(
            i=i,
            register=register,
        ):
            continue
        if i.code == Code.MOV_R32_IMM32:
            return i.immediate32
        if i.code == Code.LEA_R64_M and i.is_ip_rel_memory_operand:
            return i.ip_rel_memory_address
        break
    raise ValueError(f"Wp07 选择器常量来源变化 {prior[-1].ip:#x}")


def attribute_paths(*, image, records, code, loads):
    """Resolve the weapon attribute switch independently for parent and child."""
    jumps = [n for n, i in enumerate(code) if i.is_jmp_near_indirect]
    if not jumps:
        (start,) = loads
        return {start: []}, {}
    (j,) = jumps
    lookup, add, jump = code[j - 2 : j + 1]
    table_base = lookup.memory_base
    n = j - 3
    if code[n].code == Code.LEA_R64_M:
        n -= 1
    dec, cmp, branch = code[n - 2 : n + 1]
    if not (
        dec.code == Code.DEC_RM32
        and dec.op0_register == R.EAX
        and cmp.mnemonic == Mnemonic.CMP
        and cmp.op0_register == R.EAX
        and cmp.op1_kind in _IMMEDIATE_KINDS
        and branch.mnemonic == Mnemonic.JA
        and branch.near_branch_target in loads
        and lookup.code == Code.MOVSXD_R64_RM32
        and lookup.memory_index == R.RAX
        and lookup.memory_index_scale == 4
        and lookup.memory_displacement == 0
        and lookup.op0_register == R.RAX
        and add.mnemonic == Mnemonic.ADD
        and add.op0_register == R.RAX
        and add.op1_register == table_base
        and jump.op0_register == R.RAX
    ):
        raise ValueError(f"Wp07 蓄力炮属性分派变化 {jump.ip:#x}")

    # IHunterContextHolder.get_Hunter() -> HunterStatus -> AttackPower -> WeaponAttrType
    reads = code[n - 5 : n - 2]
    for i, (owner, name, expected, dest) in zip(
        reads,
        (
            (
                "app.cHunterContext",
                "<HunterStatus>k__BackingField",
                "app.cHunterStatus",
                R.RAX,
            ),
            ("app.cHunterStatus", "_AttackPower", "app.cHunterAttackPower", R.RAX),
            ("app.cHunterAttackPower", "_WeaponAttrType", ATTRIBUTE, R.EAX),
        ),
        strict=True,
    ):
        if not (
            i.mnemonic == Mnemonic.MOV
            and i.op0_register == dest
            and i.memory_base == R.RAX
            and i.memory_displacement
            == offset(
                records=records,
                owner=owner,
                name=name,
                expected=expected,
            )
        ):
            raise ValueError(f"Wp07 武器属性读取变化 {i.ip:#x}")
    address = _constant(
        prior=code[: j - 2],
        register=table_base,
    )
    count = cmp.immediate(1) + 1
    attributes = literals(
        records=records,
        owner=ATTRIBUTE,
    )
    if not 0 < count <= len(attributes):
        raise ValueError("Wp07 武器属性分派表范围异常")
    data = image.read_function_bytes(
        virtual_address=address,
        requested_length=count * 4,
    )
    targets = [address + offset for (offset,) in struct.iter_unpack("<i", data)]
    paths = {ip: [] for ip in loads}
    for name, value in sorted(
        attributes.items(),
        key=lambda pair: pair[1],
    ):
        # dec eax, then unsigned comparison. Zero wraps into the default case.
        ip = targets[value - 1] if 1 <= value <= count else branch.near_branch_target
        paths[ip].append(name)
    if len(targets) != count or not all(paths.values()):
        raise ValueError("Wp07 武器属性分派存在未解析入口")
    return paths, dict(
        attributeRead=hex(reads[-1].ip),
        jumpTable=hex(address),
    )


def _index(*, code, start, value, create, mode):
    """Evaluate just the integer slice. Unknown writes invalidate their values."""
    state = {R.RAX: value}
    if mode is not None:
        source = saved(
            code=code,
            source=R.R8D,
        )
        state[RegisterExt.full_register(register=source)] = mode
    body = {i.ip: i for i in code}
    ip = body[start].next_ip
    equal = None
    seen = set()
    while ip in body and ip not in seen:
        seen.add(ip)
        i = body[ip]
        ip = i.next_ip
        if i.is_call_near and i.near_branch_target == create:
            if R.R8 in state:
                return state[R.R8], i.ip
            break
        if i.is_jmp_short_or_near:
            ip = i.near_branch_target
            continue
        if i.flow_control != FlowControl.NEXT:
            break
        dst = RegisterExt.full_register(register=i.op0_register)
        src = RegisterExt.full_register(register=i.op1_register)
        if (
            i.mnemonic == Mnemonic.CMP
            and dst in state
            and i.op1_kind in _IMMEDIATE_KINDS
        ):
            equal = state[dst] == i.immediate(1)
            continue
        if i.mnemonic == Mnemonic.TEST and dst == src and dst in state:
            equal = state[dst] == 0
            continue
        if i.rflags_modified:
            equal = None
        if i.code == Code.SETE_RM8 and state.get(dst) == 0 and equal is not None:
            state[dst] = int(equal)
        elif i.mnemonic == Mnemonic.XOR and dst == src and dst != R.NONE:
            state[dst] = 0
        elif i.code == Code.MOV_R32_IMM32:
            state[dst] = i.immediate32
        elif (
            i.code == Code.LEA_R32_M
            and i.memory_base in state
            and i.memory_index == R.NONE
        ):
            state[dst] = state[i.memory_base] + i.memory_displacement
        elif (
            i.mnemonic in (Mnemonic.ADD, Mnemonic.OR)
            and dst in state
            and i.op1_kind in _IMMEDIATE_KINDS
        ):
            operand = i.immediate(1)
            state[dst] = (
                state[dst] + operand
                if i.mnemonic == Mnemonic.ADD
                else state[dst] | operand
            )
        elif (
            i.code in (Code.CMOVE_R32_RM32, Code.CMOVNE_R32_RM32) and equal is not None
        ):
            if equal == (i.mnemonic == Mnemonic.CMOVE):
                if src not in state:
                    start_index = next(
                        j for j, ins in enumerate(code) if ins.ip == start
                    )
                    state[src] = _constant(
                        prior=code[:start_index],
                        register=src,
                    )
                state[dst] = state[src]
        elif dst != R.NONE and _writes(
            i=i,
            register=dst,
        ):
            state.pop(dst, None)
    raise ValueError(f"Wp07 无法从 _ShellType 追到 createShell {start:#x}")


def resolve(*, records, code, start, create, mode, entries):
    field = offset(
        records=records,
        owner=HANDLING,
        name="_ShellType",
        expected=SHELL_TYPE,
    )
    this = saved(
        code=code,
        source=R.RDX,
    )
    load = next(i for i in code if i.ip == start)
    if not (
        load.code == Code.MOV_R32_RM32
        and load.op0_register == R.EAX
        and load.memory_base == this
        and load.memory_displacement == field
    ):
        raise ValueError(f"Wp07 弹种入口变化 {start:#x}")
    types = literals(
        records=records,
        owner=SHELL_TYPE,
    )
    fixed = literals(
        records=records,
        owner="app.Wp07Shell.FixedID",
    )
    for name, value in sorted(
        types.items(),
        key=lambda pair: pair[1],
    ):
        if name == "MAX":
            continue
        index, call = _index(
            code=code,
            start=start,
            value=value,
            create=create,
            mode=mode,
        )
        entry = entries.get(index)
        if (
            entry is None
            or entry.fixed_id != fixed.get(entry.fixed_name)
            or name not in entry.fixed_name.split("_")
            or not entry.collision_ids
        ):
            raise ValueError(f"Wp07 {name} 弹体表项变化 {index} ({call:#x})")
        yield name, entry, dict(
            shellTypeOffset=field,
            shellTypeValue=value,
            selector=hex(start),
            createShell=hex(call),
            target=hex(create),
            entryIndex=index,
        )
