"""OBT playback paths that a scan of immediate operands alone cannot resolve."""

from __future__ import annotations

from dataclasses import dataclass, replace
from struct import iter_unpack

from iced_x86 import (
    Decoder,
    FlowControl,
    Instruction,
    MemorySizeExt,
    Mnemonic,
    OpKind,
    Register,
    RegisterExt,
)

from .il2cpp_methods import Il2CppMethodCatalog, _method_base_name
from .models import ActionSeed, Il2CppMethod, MotionSetHit
from .motion_catalogs import MotionTargetCatalog
from .motion_fields import _VOLATILE, _WRITES
from .motion_playback import _enum, _offset, _operand, _writes
from .pe import PeImage
from .scanners import _code_name, _function_length, _INSTRUCTION_INFO

_MIKIRI = "app.Wp03Action.cMikiriSlash"
_M_START = "app.Wp05Action.cMStartBase"
_M_FIRST = "app.Wp05Action.cMStart1"
_SLIDING = "app.Wp05Action.cWpSlidingSpOn"
_HANDLING = "app.cHunterWp05Handling"
_COUNT = "app.Wp05Def.MULTI_M_START"
_DIR = "app.Wp05Def.DIR_TYPE"
_ACTION = "app.cHunterActionBase"
_HUNTER = "app.HunterCharacter"

# Only these constructor fields have a reviewed playback path.
_READERS = {
    "app.WpCommonActions.cWallDashAttackBase": (
        "doUpdate",
        {"_JumpMotionID", "_FallMotionID"},
    ),
    "app.WpCommonActions.cGuardReaction_Block": ("doUpdate", {"_PushLoopMotion"}),
    "app.Wp03Action.cBoostRenzokuSlash": ("doEnter", {"_StartMotionID"}),
    "app.Wp04Action.cBounceAttackBase": (
        "doEnter",
        {"_Motion", "_BoostMotion", "_AfterMissMotion", "_AfterMissBoostMotion"},
    ),
    "app.Wp09Action.cWpFlyOn": ("doUpdate", {"_AttackMotionID", "_LoopMotionID"}),
    "app.WpGunActions.cJumpAttack": ("doEnter", {"_AttackMotionID"}),
}

EXTRA_TYPES = {
    *_READERS,
    _MIKIRI,
    _M_START,
    _M_FIRST,
    _SLIDING,
    _HANDLING,
    _COUNT,
    _DIR,
    _ACTION,
    _HUNTER,
    "app.Wp05Action.cMStart2",
    "app.Wp05Action.cMStart3",
}


def _one(*, items, source):
    matches = list(items)
    if len(matches) != 1:
        raise ValueError(f"{source} 应唯一，实际有 {len(matches)} 个候选")
    return matches[0]


def _method(*, methods: Il2CppMethodCatalog, owner: str, name: str) -> Il2CppMethod:
    return _one(
        items=(
            m
            for m in methods.target_methods[owner]
            if _method_base_name(method_name=m.method_name) == name
        ),
        source=f"{owner}.{name}",
    )


def _motion_offset(*, methods, owner, name):
    return _one(
        items=(
            f.offset
            for f in methods.motion_fields(type_name=owner).values()
            if f.name == name
        ),
        source=f"{owner}.{name}",
    )


def _jump_table(*, jump, previous, image):
    """Bounds check, RIP-relative base, signed 32-bit entries, indirect jump."""
    add = previous[jump.ip]
    load = previous[add.ip]
    base = previous[load.ip]
    guard = previous[base.ip]
    limit = previous[guard.ip]
    index = jump.op0_register
    if not (
        jump.mnemonic == Mnemonic.JMP
        and index != Register.NONE
        and limit.mnemonic == Mnemonic.CMP
        and RegisterExt.full_register(register=limit.op0_register) == index
        and limit.op1_kind
        in {OpKind.IMMEDIATE8TO32, OpKind.IMMEDIATE8TO64, OpKind.IMMEDIATE32}
        and guard.mnemonic == Mnemonic.JA
        and base.mnemonic == Mnemonic.LEA
        and base.is_ip_rel_memory_operand
        and base.op0_register != index
        and load.mnemonic == Mnemonic.MOVSXD
        and load.op0_register == load.memory_index == index
        and load.memory_base == base.op0_register
        and load.memory_index_scale == 4
        and load.memory_displacement == 0
        and add.mnemonic == Mnemonic.ADD
        and add.op0_register == index
        and add.op1_register == base.op0_register
    ):
        raise ValueError(f"动画分支相对跳转表结构变化 {jump.ip:#x}")
    address = base.ip_rel_memory_address
    size = (limit.immediate(operand=1) + 1) * load.memory_index_scale
    data = image.read_rdata(
        address=address,
        size=size,
    )
    if len(data) != size:
        raise ValueError(f"动画分支相对跳转表不完整 {address:#x}")
    return limit, tuple(
        address + delta
        for (delta,) in iter_unpack(
            "<i",
            data,
        )
    )


class _Body:
    """Reachable instructions and receiver aliases, including guarded switches."""

    def __init__(self, *, methods, image, records, method):
        self.source = f"{method.type_name}.{method.method_name}"
        address = method.function_address
        if method.type_name in EXTRA_TYPES:
            detail = records[method.type_name]["methods"][method.method_name]
            name = _method_base_name(method_name=method.method_name)
            returns = {
                "doEnter": "ace.ActionDef.ENTER_RESULT",
                "doUpdate": "ace.ActionDef.UPDATE_RESULT",
            }
            if (
                detail.get("params")
                or detail.get("impl_flags") != "HasThis"
                or detail["returns"]["type"]
                != returns.get(
                    name,
                    "System.Void",
                )
                or int(
                    detail["function"],
                    base=16,
                )
                != address
            ):
                raise ValueError(f"{self.source} 方法签名变化")
        data = image.read_function_bytes(
            virtual_address=address,
            requested_length=_function_length(
                addresses=methods.function_addresses,
                address=address,
                maximum=4096,
            ),
        )
        code = {
            i.ip: i
            for i in Decoder(
                bitness=64,
                data=data,
                ip=address,
            )
        }
        self.previous = {i.next_ip: i for i in code.values()}
        self.chara = _offset(
            records=records,
            owner=_ACTION,
            name="<Chara>k__BackingField",
            expected=_HUNTER,
        )
        supporter = _offset(
            records=records,
            owner=_HUNTER,
            name="_HunterMotionSupporter",
            expected="app.HunterCharacter.cMotionSupporter",
        )
        # Keep only facts shared by every incoming path. A call destroys the
        # volatile argument registers, but not a saved receiver or boolean.
        self.incoming = {address: {Register.RDX: "this"}}
        self.edges = {}
        self.tables = {}
        pending = [address]
        while pending:
            ip = pending.pop()
            i = code[ip]
            state = self.incoming[ip].copy()
            flow = i.flow_control
            if flow in {FlowControl.CALL, FlowControl.INDIRECT_CALL}:
                for reg in _VOLATILE:
                    state.pop(
                        reg,
                        None,
                    )
            elif flow == FlowControl.NEXT:
                role = None
                dst = i.op0_register
                if i.mnemonic == Mnemonic.MOV and dst != Register.NONE:
                    if RegisterExt.size(register=dst) == 8:
                        if i.op1_kind == OpKind.REGISTER:
                            role = state.get(i.op1_register)
                        elif (
                            i.op1_kind == OpKind.MEMORY
                            and i.memory_index == Register.NONE
                        ):
                            role = {
                                ("this", 0): "vtable",
                                ("this", self.chara): "chara",
                                ("chara", supporter): "supporter",
                            }.get((state.get(i.memory_base), i.memory_displacement))
                    elif (
                        i.op1_kind == OpKind.IMMEDIATE8 and i.immediate(operand=1) == 1
                    ):
                        role = ("true", dst)
                elif (
                    i.mnemonic == Mnemonic.XOR and dst == i.op1_register == Register.R9D
                ):
                    role = "zero"
                for used in _INSTRUCTION_INFO.info(instruction=i).used_registers():
                    if used.access in _WRITES:
                        state.pop(
                            RegisterExt.full_register(register=used.register),
                            None,
                        )
                if role:
                    state[RegisterExt.full_register(register=dst)] = role

            if ip not in self.edges:
                successors = []
                if flow in {
                    FlowControl.UNCONDITIONAL_BRANCH,
                    FlowControl.CONDITIONAL_BRANCH,
                }:
                    successors.append(i.near_branch_target)
                if flow in {
                    FlowControl.NEXT,
                    FlowControl.CALL,
                    FlowControl.INDIRECT_CALL,
                    FlowControl.CONDITIONAL_BRANCH,
                }:
                    successors.append(i.next_ip)
                if flow == FlowControl.INDIRECT_BRANCH:
                    limit, cases = _jump_table(
                        jump=i,
                        previous=self.previous,
                        image=image,
                    )
                    if not all(case in code for case in cases):
                        raise ValueError(f"{self.source} 跳转表指向方法外或指令中间")
                    self.tables[limit.ip] = cases
                    successors.extend(cases)
                self.edges[ip] = [s for s in successors if s in code]
            for target in self.edges[ip]:
                old = self.incoming.get(target)
                merged = (
                    state
                    if old is None
                    else {reg: v for reg, v in state.items() if old.get(reg) == v}
                )
                if old != merged:
                    self.incoming[target] = merged
                    pending.append(target)
        self.at = {ip: i for ip, i in code.items() if ip in self.incoming}

    def member(self, *, i, offset):
        return (
            i.memory_index == Register.NONE
            and i.memory_displacement == offset
            and self.incoming[i.ip].get(i.memory_base) == "this"
        )

    def reaches(self, *, start, end, preserve=None):
        """Can this branch reach end without replacing the selected field?"""
        pending = [start]
        seen = set()
        while pending:
            ip = pending.pop()
            if ip == end:
                return True
            if ip in seen:
                continue
            seen.add(ip)
            i = self.at[ip]
            if preserve is not None and self.incoming[ip].get(i.memory_base) == "this":
                if any(
                    m.access in _WRITES
                    and m.displacement < preserve + 4
                    and preserve
                    < m.displacement + MemorySizeExt.size(memory_size=m.memory_size)
                    for m in _INSTRUCTION_INFO.info(instruction=i).used_memory()
                ):
                    continue
            pending.extend(self.edges[ip])
        return False

    def transfer(self, *, target):
        return _one(
            items=(
                i
                for i in self.at.values()
                if i.flow_control
                in {FlowControl.CALL, FlowControl.UNCONDITIONAL_BRANCH}
                and i.near_branch_target == target.function_address
                and self.incoming[i.ip].get(Register.RDX) == "this"
            ),
            source=f"{self.source} → {target.type_name}.{target.method_name}",
        )


def _play_address(*, body, read, play_target):
    # Preserve the argument through shared blocks and backwards jumps. A LEA
    # only supplies an address until the pointed-to UInt32 reaches R8D.
    pending = [
        (read.next_ip, read.op0_register if read.mnemonic == Mnemonic.LEA else None)
    ]
    seen = set()
    calls = set()
    while pending:
        ip, pointer = pending.pop()
        if (ip, pointer) in seen:
            continue
        seen.add((ip, pointer))
        i = body.at[ip]
        if i.flow_control in {FlowControl.CALL, FlowControl.INDIRECT_CALL}:
            if pointer is None and i.near_branch_target == play_target:
                calls.add(ip)
            continue
        if (
            pointer is not None
            and i.mnemonic == Mnemonic.MOV
            and i.op0_register == Register.R8D
            and i.op1_kind == OpKind.MEMORY
            and _operand(
                i=i,
                base=pointer,
                offset=0,
            )
        ):
            pointer = None
        elif _writes(
            instruction=i,
            register=pointer or Register.R8,
        ):
            continue
        pending.extend((target, pointer) for target in body.edges[ip])
    if len(calls) > 1:
        raise ValueError(f"{body.source} 动画读取 {read.ip:#x} 对应多个播放调用")
    return next(
        iter(calls),
        None,
    )


def _reader(*, body, offset, play_target):
    read, play = _one(
        items=(
            (read, play)
            for read in body.at.values()
            if read.op1_kind == OpKind.MEMORY
            and body.member(
                i=read,
                offset=offset,
            )
            and (read.mnemonic, read.op0_register)
            in {(Mnemonic.MOV, Register.R8D), (Mnemonic.LEA, Register.RAX)}
            and (
                play := _play_address(
                    body=body,
                    read=read,
                    play_target=play_target,
                )
            )
            is not None
        ),
        source=f"{body.source} 字段 +{offset:#x} 到 setMotion 的读取点",
    )
    args = body.incoming[play]
    if args.get(Register.RDX) != "supporter" or args.get(Register.R9) != "zero":
        raise ValueError(f"{body.source} setMotion 接收对象或层参数变化 {play:#x}")
    return read, play


def _field_playback(*, hit, play_target, methods, records, image):
    field = dict(hit.field_evidence)
    owner = field["declaringType"]
    if field["writeWidth"] != 16 or owner not in _READERS:
        return hit
    name, fields = _READERS[owner]
    if field["fieldName"] not in fields:
        return hit
    offset = _offset(
        records=records,
        owner=owner,
        name=field["fieldName"],
        expected="System.UInt32",
    )
    lineage = methods.lineage(type_name=hit.action_class)
    if offset != field["fieldOffset"] or owner not in lineage:
        raise ValueError(f"动画字段与声明类型不匹配 {owner}.{field['fieldName']}")
    # Wp09 overrides several readers. Follow the actual receiver through
    # each override and reject a replacement of the constructor value.
    inputs = dict(
        methods=methods,
        image=image,
        records=records,
    )
    reader = _method(
        methods=methods,
        owner=owner,
        name=name,
    )
    implementation = _implementation(
        methods=methods,
        lineage=lineage,
        name=name,
    )
    if implementation != owner:
        override = _method(
            methods=methods,
            owner=implementation,
            name=name,
        )
        caller = _Body(
            method=override,
            **inputs,
        )
        transfer = caller.transfer(target=reader)
        if not caller.reaches(
            start=override.function_address,
            end=transfer.ip,
            preserve=offset,
        ):
            raise ValueError(f"{caller.source} 调用基类前覆盖了 {field['fieldName']}")
    body = _Body(
        method=reader,
        **inputs,
    )
    read, play = _reader(
        body=body,
        offset=offset,
        play_target=play_target,
    )
    return replace(
        hit,
        field_evidence=(
            *hit.field_evidence,
            ("fieldReadAddress", hex(read.ip)),
            ("playAddress", hex(play)),
            ("setMotionTarget", hex(play_target)),
        ),
    )


@dataclass(frozen=True, slots=True)
class _Branch:
    kind: str
    method: Il2CppMethod
    instruction: Instruction
    value: int
    addresses: tuple[int, ...]


def _mikiri(*, methods, image, records, play_target):
    method = _method(
        methods=methods,
        owner=_MIKIRI,
        name="doEnter",
    )
    body = _Body(
        methods=methods,
        image=image,
        records=records,
        method=method,
    )
    motion = _motion_offset(
        methods=methods,
        owner=_MIKIRI,
        name="_Motion",
    )
    red = _offset(
        records=records,
        owner=_MIKIRI,
        name="_IsRed",
        expected="System.Boolean",
    )
    read, play = _reader(
        body=body,
        offset=motion,
        play_target=play_target,
    )
    # Follow only writes to the value register. The compiler interleaves
    # unrelated notification arguments with _Motion = base + (_IsRed << shift).
    flag = _one(
        items=(
            i
            for i in body.at.values()
            if i.mnemonic == Mnemonic.MOVZX
            and i.op1_kind == OpKind.MEMORY
            and MemorySizeExt.size(memory_size=i.memory_size) == 1
            and body.member(
                i=i,
                offset=red,
            )
        ),
        source=f"{_MIKIRI}._IsRed",
    )
    value = flag.op0_register
    current = body.at[flag.next_ip]
    operations = []
    while current.flow_control == FlowControl.NEXT:
        if (
            current.mnemonic == Mnemonic.MOV
            and current.op0_kind == OpKind.MEMORY
            and body.member(
                i=current,
                offset=motion,
            )
        ):
            break
        if _writes(
            instruction=current,
            register=RegisterExt.full_register(register=value),
        ):
            operations.append(current)
        current = body.at[current.next_ip]
    if not (
        len(operations) == 2
        and RegisterExt.size(register=value) == 4
        and operations[0].mnemonic == Mnemonic.SHL
        and operations[0].op1_kind == OpKind.IMMEDIATE8
        and 0 < operations[0].immediate(operand=1) < 32
        and operations[1].mnemonic == Mnemonic.ADD
        and operations[1].op1_kind == OpKind.IMMEDIATE32
        and operations[0].op0_register
        == operations[1].op0_register
        == current.op1_register
        == value
        and current.mnemonic == Mnemonic.MOV
        and body.reaches(
            start=current.next_ip,
            end=read.ip,
            preserve=motion,
        )
    ):
        raise ValueError(f"{_MIKIRI}._IsRed 到 _Motion 的计算或播放路径变化")
    shift, add = operations
    return _Branch(
        kind="red",
        method=method,
        instruction=add,
        value=add.immediate(operand=1) + (1 << shift.immediate(operand=1)),
        addresses=(add.ip, play),
    )


def _flag_branch(*, body, offset, condition, target_op, field=None):
    return _one(
        items=(
            branch
            for i in body.at.values()
            if i.mnemonic == Mnemonic.CMP
            and i.op0_kind == OpKind.MEMORY
            and body.member(
                i=i,
                offset=offset,
            )
            and MemorySizeExt.size(memory_size=i.memory_size) == 1
            and i.op1_kind == OpKind.IMMEDIATE8
            and i.immediate(operand=1) == 0
            and (branch := body.at[i.next_ip]).mnemonic == condition
            and (target := body.at[branch.near_branch_target]).mnemonic == target_op
            and (
                field is None
                or body.member(
                    i=target,
                    offset=field,
                )
            )
        ),
        source=f"{body.source} 标志 +{offset:#x} 的分支",
    )


def _direction(*, body, direction, dirs, flags):
    # Nonzero _Dir indexes a signed relative table after DEC. The front-only
    # override must instead feed the zero case, and the fixed override selects N.
    limit = body.at[
        _one(
            items=body.tables,
            source=f"{body.source} 方向表",
        )
    ]
    cases = body.tables[limit.ip]
    dec = body.previous[limit.ip]
    branch = _one(
        items=(
            i
            for i in body.at.values()
            if i.mnemonic == Mnemonic.JNE and i.near_branch_target == dec.ip
        ),
        source=f"{body.source} 方向判断",
    )
    test = body.previous[branch.ip]
    read = body.previous[test.ip]
    if not (
        read.mnemonic == Mnemonic.MOV
        and read.op1_kind == OpKind.MEMORY
        and body.member(
            i=read,
            offset=direction,
        )
        and test.mnemonic == Mnemonic.TEST
        and test.op0_register
        == test.op1_register
        == read.op0_register
        == dec.op0_register
        == limit.op0_register
        and dec.mnemonic == Mnemonic.DEC
        and dirs["F"] == 0
        and set(dirs.values()) == set(range(len(cases) + 1))
        and dirs["N"] > 0
    ):
        raise ValueError(f"{body.source} 方向选择变化")
    default = next(
        i
        for i in body.at.values()
        if i.mnemonic == Mnemonic.MOV
        and i.op0_kind == OpKind.MEMORY
        and body.member(
            i=i,
            offset=direction,
        )
    )
    front = _flag_branch(
        body=body,
        offset=flags["_IsFrontOnly"],
        condition=Mnemonic.JNE,
        target_op=Mnemonic.XOR,
    )
    zero = body.at[front.near_branch_target]
    jump = body.at[zero.next_ip]
    store = body.at[jump.near_branch_target]
    fixed = _flag_branch(
        body=body,
        offset=flags["_IsFixedN"],
        condition=Mnemonic.JNE,
        target_op=Mnemonic.MOV,
        field=direction,
    )
    neutral = body.at[fixed.near_branch_target]
    if not (
        default.op1_kind == OpKind.IMMEDIATE32
        and default.immediate(operand=1) == dirs["N"]
        and body.reaches(
            start=default.next_ip,
            end=read.ip,
            preserve=direction,
        )
        and zero.op0_register == zero.op1_register == store.op1_register
        and jump.mnemonic == Mnemonic.JMP
        and store.mnemonic == Mnemonic.MOV
        and store.op0_kind == OpKind.MEMORY
        and body.member(
            i=store,
            offset=direction,
        )
        and neutral.op0_kind == OpKind.MEMORY
        and body.member(
            i=neutral,
            offset=direction,
        )
        and neutral.op1_kind == OpKind.IMMEDIATE32
        and neutral.immediate(operand=1) == dirs["N"]
        and body.reaches(
            start=store.next_ip,
            end=fixed.ip,
            preserve=direction,
        )
        and body.reaches(
            start=neutral.next_ip,
            end=read.ip,
            preserve=direction,
        )
    ):
        raise ValueError(f"{body.source} 强制前方或中立方向的写入变化")
    return cases[dirs["N"] - 1]


def _count_access(*, body, start, offset, operation, image, records):
    # The setter and the N case both cast the hunter's handling object to
    # cHunterWp05Handling before touching MStartCount. Exclude the null path.
    chara = body.at[start]
    if not (
        chara.mnemonic == Mnemonic.MOV
        and chara.op1_kind == OpKind.MEMORY
        and body.member(
            i=chara,
            offset=body.chara,
        )
    ):
        raise ValueError(f"{body.source} MStartCount 的猎人对象变化")
    i = chara
    while i.flow_control == FlowControl.NEXT:
        i = body.at[i.next_ip]
    guard = i
    test = body.previous[guard.ip]
    candidate = test.op0_register
    obj = body.at[guard.next_ip]
    cls = body.at[obj.next_ip]
    zero = body.at[cls.next_ip]
    check = body.at[zero.next_ip]
    i = body.at[check.next_ip]
    access = body.at[i.next_ip]
    if not (
        i.mnemonic == Mnemonic.CMOVE
        and i.op1_register == candidate
        and guard.mnemonic == Mnemonic.JE
        and test.mnemonic == Mnemonic.TEST
        and candidate == test.op1_register
        and obj.mnemonic == cls.mnemonic == Mnemonic.MOV
        and _operand(
            i=obj,
            base=candidate,
            offset=0,
        )
        and _operand(
            i=cls,
            base=obj.op0_register,
            offset=0,
        )
        and zero.mnemonic == Mnemonic.XOR
        and zero.op0_register == zero.op1_register
        and RegisterExt.full_register(register=zero.op0_register) == i.op0_register
        and check.op0_register == cls.op0_register
        and check.mnemonic == Mnemonic.CMP
        and check.is_ip_rel_memory_operand
        and access.mnemonic == operation
        and access.op0_kind == OpKind.MEMORY
        and _operand(
            i=access,
            base=i.op0_register,
            offset=offset,
        )
        and MemorySizeExt.size(memory_size=access.memory_size) == 4
        and access.op1_kind in {OpKind.IMMEDIATE8TO32, OpKind.IMMEDIATE32}
    ):
        raise ValueError(f"{body.source} MStartCount 读写或类型判断变化")
    pointer = image.read_function_bytes(
        virtual_address=check.ip_rel_memory_address,
        requested_length=8,
    )
    if len(pointer) != 8 or image.rva(
        address=int.from_bytes(
            bytes=pointer,
            byteorder="little",
        )
    ) != image.rva(
        address=int(
            records[_HANDLING]["address"],
            base=16,
        )
    ):
        raise ValueError(f"{body.source} MStartCount 所属处理器变化")
    return access


def _implementation(*, methods, lineage, name):
    for cls in lineage:
        if any(
            _method_base_name(method_name=m.method_name) == name
            for m in methods.target_methods[cls]
        ):
            return cls
    raise ValueError(f"{lineage[0]} 缺少 {name} 的实现")


def _music_count(*, methods, records, body, image, lineage, start, vtable_bias):
    owner = _implementation(
        methods=methods,
        lineage=lineage,
        name="setMStartCount",
    )
    setter = _method(
        methods=methods,
        owner=owner,
        name="setMStartCount",
    )
    base = _method(
        methods=methods,
        owner=_M_START,
        name="setMStartCount",
    )
    slot = records[_M_START]["methods"][base.method_name]["vtable_index"]
    # The header size is measured from two virtual calls in this same dump.
    dispatch = _one(
        items=(
            i
            for i in body.at.values()
            if i.flow_control == FlowControl.INDIRECT_CALL
            and i.memory_index == Register.NONE
            and i.memory_displacement == vtable_bias + slot * 8
            and body.incoming[i.ip].get(i.memory_base) == "vtable"
            and body.incoming[i.ip].get(Register.RDX) == "this"
        ),
        source=f"{body.source} → {owner}.setMStartCount",
    )
    if records[owner]["methods"][setter.method_name]["vtable_index"] != slot:
        raise ValueError(f"{owner}.setMStartCount 虚方法槽变化")
    offset = _offset(
        records=records,
        owner=_HANDLING,
        name="<MStartCount>k__BackingField",
        expected=_COUNT,
    )
    count = _count_access(
        body=_Body(
            methods=methods,
            image=image,
            records=records,
            method=setter,
        ),
        start=setter.function_address,
        offset=offset,
        operation=Mnemonic.MOV,
        image=image,
        records=records,
    )
    compare = _count_access(
        body=body,
        start=start,
        offset=offset,
        operation=Mnemonic.CMP,
        image=image,
        records=records,
    )
    gate = body.at[compare.next_ip]
    counts = _enum(
        records=records,
        owner=_COUNT,
    )
    if not (
        gate.mnemonic == Mnemonic.JNE
        and compare.immediate(operand=1) == counts["ONE"]
        and count.immediate(operand=1)
        in {counts["ONE"], counts["TWO"], counts["THREE"]}
        and (count.immediate(operand=1) == compare.immediate(operand=1))
        == (_M_FIRST in lineage)
        and body.reaches(
            start=dispatch.next_ip,
            end=start,
        )
    ):
        raise ValueError(f"{owner}.setMStartCount 与方向 N 的次数判断不一致")
    return gate


def _entry_flag(*, owner, flags, methods, records, image, base):
    ctor = _method(
        methods=methods,
        owner=owner,
        name=".ctor",
    )
    init = _Body(
        methods=methods,
        image=image,
        records=records,
        method=ctor,
    )
    base_call = init.transfer(
        target=_method(
            methods=methods,
            owner=_M_START,
            name=".ctor",
        )
    )
    writes = []
    for i in init.at.values():
        if (
            i.op0_kind != OpKind.MEMORY
            or init.incoming[i.ip].get(i.memory_base) != "this"
        ):
            continue
        width = MemorySizeExt.size(memory_size=i.memory_size)
        for name, offset in flags.items():
            if i.memory_displacement <= offset < i.memory_displacement + width:
                reg = i.op1_register
                if not (
                    i.mnemonic == Mnemonic.MOV
                    and width == 1
                    and i.memory_index == Register.NONE
                    and reg != Register.NONE
                    and init.incoming[i.ip].get(RegisterExt.full_register(register=reg))
                    == ("true", reg)
                    and base_call.flow_control == FlowControl.CALL
                    and init.reaches(
                        start=base_call.next_ip,
                        end=i.ip,
                    )
                ):
                    raise ValueError(f"{owner} 构造标志 {name} 写入变化")
                writes.append((name, i))
    if _M_FIRST not in methods.lineage(type_name=owner):
        if (
            writes
            or base_call.flow_control != FlowControl.CALL
            or not any(
                i.flow_control == FlowControl.UNCONDITIONAL_BRANCH
                and i.near_branch_target not in init.at
                and init.incoming[i.ip].get(Register.RDX) == "this"
                and init.reaches(
                    start=base_call.next_ip,
                    end=i.ip,
                )
                for i in init.at.values()
            )
        ):
            raise ValueError(f"{owner} 基类构造或跳跃落地标志变化")
        return None, ()
    first = _method(
        methods=methods,
        owner=_M_FIRST,
        name="doEnter",
    )
    call = _Body(
        methods=methods,
        image=image,
        records=records,
        method=first,
    ).transfer(target=base)
    if (
        ctor.function_address
        == _method(
            methods=methods,
            owner=_M_FIRST,
            name=".ctor",
        ).function_address
    ):
        if writes or base_call.flow_control != FlowControl.UNCONDITIONAL_BRANCH:
            raise ValueError(f"{owner} 默认构造路径变化")
        return None, (call.ip,)
    flag, write = _one(
        items=writes,
        source=f"{owner} 构造标志",
    )
    if owner == _SLIDING:
        entry = _method(
            methods=methods,
            owner=owner,
            name="doEnter",
        )
        tail = _Body(
            methods=methods,
            image=image,
            records=records,
            method=entry,
        ).transfer(target=first)
        if flag != "_IsFixedN":
            raise ValueError(f"{owner} 没有固定中立方向")
        return flag, (write.ip, tail.ip, call.ip)
    return flag, (write.ip,)


def _music_start(*, owner, methods, records, image, play_target, hits, vtable_bias):
    base = _method(
        methods=methods,
        owner=_M_START,
        name="doEnter",
    )
    body = _Body(
        methods=methods,
        image=image,
        records=records,
        method=base,
    )
    motion = _motion_offset(
        methods=methods,
        owner=owner,
        name="_StartMotionID",
    )
    read, play = _reader(
        body=body,
        offset=motion,
        play_target=play_target,
    )
    flags = {
        name: _offset(
            records=records,
            owner=_M_START,
            name=name,
            expected="System.Boolean",
        )
        for name in ("_IsJumpToLand", "_IsFrontOnly", "_IsFixedN")
    }
    direction = _offset(
        records=records,
        owner=_M_START,
        name="_Dir",
        expected=_DIR,
    )
    start = _direction(
        body=body,
        direction=direction,
        dirs=_enum(
            records=records,
            owner=_DIR,
        ),
        flags=flags,
    )
    lineage = methods.lineage(type_name=owner)
    gate = _music_count(
        vtable_bias=vtable_bias,
        methods=methods,
        records=records,
        body=body,
        image=image,
        lineage=lineage,
        start=start,
    )
    landing_gate = _flag_branch(
        body=body,
        offset=flags["_IsJumpToLand"],
        condition=Mnemonic.JNE,
        target_op=Mnemonic.MOV,
        field=motion,
    )
    landing = body.at[landing_gate.near_branch_target]
    back_gate = _flag_branch(
        body=body,
        offset=_offset(
            records=records,
            owner=_M_START,
            name="_IsPreBackAttack",
            expected="System.Boolean",
        ),
        condition=Mnemonic.JE,
        target_op=Mnemonic.MOV,
        field=motion,
    )
    neutral = body.at[back_gate.near_branch_target]
    pre_back = body.at[back_gate.next_ip]
    fallback = body.at[gate.near_branch_target]
    select = body.transfer(
        target=_method(
            methods=methods,
            owner=_M_START,
            name="setMfrontToMfront",
        )
    )
    join = body.at[select.next_ip]
    if not (
        gate.next_ip == body.previous[back_gate.ip].ip
        and body.reaches(
            start=landing_gate.next_ip,
            end=start,
        )
        and fallback.mnemonic == Mnemonic.MOV
        and fallback.op0_register == Register.R8D
        and body.member(
            i=fallback,
            offset=direction,
        )
        and _play_address(
            body=body,
            read=fallback,
            play_target=select.near_branch_target,
        )
        == select.ip
        and join.mnemonic == Mnemonic.MOV
        and join.op1_kind == OpKind.MEMORY
        and body.member(
            i=join,
            offset=motion,
        )
        and body.reaches(
            start=join.next_ip,
            end=read.ip,
            preserve=motion,
        )
        and all(
            i.mnemonic == Mnemonic.MOV
            and i.op0_kind == OpKind.MEMORY
            and i.op1_kind == OpKind.IMMEDIATE32
            and body.member(
                i=i,
                offset=motion,
            )
            and body.reaches(
                start=i.next_ip,
                end=join.ip,
                preserve=motion,
            )
            for i in (landing, neutral, pre_back)
        )
    ):
        raise ValueError(f"{owner} 起手选择与 _StartMotionID 播放路径变化")
    flag, entry = _entry_flag(
        owner=owner,
        flags=flags,
        methods=methods,
        records=records,
        image=image,
        base=base,
    )
    if _M_FIRST not in lineage:
        if (
            _implementation(
                methods=methods,
                lineage=lineage,
                name="doEnter",
            )
            != _M_START
        ):
            raise ValueError(f"{owner} 未继承 {_M_START}.doEnter")
        # Later performances skip landing and both sides of the pre-back gate.
        skipped = {landing.ip, neutral.ip, pre_back.ip}
        hits[:] = [
            h
            for h in hits
            if h.function_address != base.function_address
            or h.instruction_address not in skipped
        ]
        return None
    if flag == "_IsJumpToLand":
        kind = "horn_landing"
        store = landing
        check = body.previous[landing_gate.ip]
    elif flag is None or owner == _SLIDING:
        kind = "horn_sliding" if owner == _SLIDING else "horn_neutral"
        store = neutral
        check = body.previous[gate.ip]
    else:
        # Front-only uses F. The other fixed-N classes enter through cWpSpOn,
        # not the reviewed sliding override.
        return None
    if (
        owner != _SLIDING
        and _implementation(
            methods=methods,
            lineage=lineage,
            name="doEnter",
        )
        != _M_FIRST
    ):
        raise ValueError(f"{owner} 未继承 {_M_FIRST}.doEnter")
    return _Branch(
        kind=kind,
        method=base,
        instruction=store,
        value=store.immediate(operand=1),
        addresses=(*entry, check.ip, store.ip, play),
    )


def branch_addresses(
    *, image, methods, records, play_target, vtable_bias
) -> dict[tuple[str, int], tuple[str, tuple[str, ...]]]:
    inputs = dict(
        image=image,
        methods=methods,
        records=records,
        play_target=play_target,
    )
    red = _mikiri(**inputs)
    result = {(_MIKIRI, red.value): (red.kind, tuple(hex(ip) for ip in red.addresses))}
    for owner in sorted(methods.target_methods):
        if _M_FIRST not in methods.lineage(type_name=owner):
            continue
        branch = _music_start(
            vtable_bias=vtable_bias,
            owner=owner,
            hits=[],
            **inputs,
        )
        if branch is not None:
            result[owner, branch.value] = (
                branch.kind,
                tuple(hex(ip) for ip in branch.addresses),
            )
    return result


def refine_motion_hits(
    *,
    action: ActionSeed,
    play_target: int,
    vtable_bias: int,
    hits: list[MotionSetHit],
    methods: Il2CppMethodCatalog,
    records: dict,
    targets: MotionTargetCatalog,
    image: PeImage,
) -> list[MotionSetHit]:
    inputs = dict(
        play_target=play_target,
        methods=methods,
        image=image,
        records=records,
    )
    result = [
        (
            _field_playback(
                hit=hit,
                **inputs,
            )
            if hit.field_evidence
            else hit
        )
        for hit in hits
    ]
    if action.class_name == _MIKIRI:
        branch = _mikiri(**inputs)
    elif _M_START in methods.lineage(type_name=action.class_name):
        branch = _music_start(
            vtable_bias=vtable_bias,
            owner=action.class_name,
            hits=result,
            **inputs,
        )
    else:
        return result
    if branch is not None:
        method, instruction = branch.method, branch.instruction
        target = targets.find(
            scope=action.scope,
            motion_set_id=branch.value,
        )
        if target is None:
            raise ValueError(
                f"{action.class_name} 的 {branch.kind} 动作 {branch.value:#x} 缺少 MOTLIST 记录"
            )
        result.append(
            MotionSetHit(
                action_class=method.type_name,
                method_name=method.method_name,
                function_address=method.function_address,
                instruction_address=instruction.ip,
                instruction_code=_code_name(code=instruction.code),
                immediate_operand=1,
                target=target,
            )
        )
    return result
