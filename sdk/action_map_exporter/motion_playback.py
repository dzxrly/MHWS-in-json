"""Recover MotionSet choices from typed fields, native selectors and setMotion."""

from __future__ import annotations

from dataclasses import replace
from struct import unpack

from iced_x86 import (
    Decoder,
    FlowControl,
    Instruction,
    Mnemonic,
    OpKind,
    Register,
    RegisterExt,
)

from .il2cpp_methods import _method_base_name
from .models import MotionSetHit
from .motion_fields import _VOLATILE, _WRITES
from .scanners import _code_name, _function_length, _INSTRUCTION_INFO
from .shared.native_validation import _method

_SUPPORTER = "ace.cCharacterMotionSupporter"
_DIRECTION = "ace.AceUtil.DIR4_FBLR"
_PHASE = "app.HunterDef.MOTION_PHASE"
EXTRA_TYPES: set[str] = {
    _SUPPORTER,
    _DIRECTION,
    _PHASE,
    "app.HunterCharacter",
    "app.HunterCharacter.cMotionSupporter",
    "app.motion_track.HunterBasic",
    "app.Wp10Action.cBatonMoveAttack",
    "app.Wp06Action.cJumpStabLandStab",
}


def set_motion_address(*, records: dict) -> int:
    return _method(
        records=records,
        identity=dict(
            type=_SUPPORTER,
            method="setMotion",
            parameters=["System.UInt32", "System.Int32"],
            parameterModifiers=[None, None],
            returns="System.Void",
            implFlags="HasThis",
        ),
    )


def _offset(*, records, owner, name, expected):
    field = records[owner]["fields"][name]
    if field["type"] != expected or "Static" in field["flags"]:
        raise ValueError(f"{owner}.{name} 字段类型变化")
    return int(field["offset_from_base"], 16)


def _enum(*, records, owner):
    fields = records[owner]["fields"]
    if fields["value__"]["type"] != "System.Int32":
        raise ValueError(f"{owner} 枚举底层类型变化")
    return {
        name: (item["default"] if item["default"] < 2**31 else item["default"] - 2**32)
        for name, item in fields.items()
        if item["type"] == owner and "Literal" in item["flags"]
    }


def _writes(*, instruction, register):
    return any(
        used.access in _WRITES and RegisterExt.full_register(used.register) == register
        for used in _INSTRUCTION_INFO.info(instruction).used_registers()
    )


def _switch_targets(*, image, body, jump):
    """Decode the guarded relative switch shared by phase and direction readers."""
    instructions = list(body.values())
    index = list(body).index(jump.ip)
    if index < 5:
        return ()
    check, guard, table, load, add = instructions[index - 5 : index]
    if not (
        check.mnemonic == Mnemonic.CMP
        and check.op0_register in {Register.EAX, Register.RAX}
        and check.op1_kind
        in {
            OpKind.IMMEDIATE8TO32,
            OpKind.IMMEDIATE8TO64,
            OpKind.IMMEDIATE32,
            OpKind.IMMEDIATE32TO64,
        }
        and check.immediate(1) < len(body)
        and guard.mnemonic == Mnemonic.JA
        and table.mnemonic == Mnemonic.LEA
        and table.is_ip_rel_memory_operand
        and table.op0_register == Register.RCX
        and str(load) == "movsxd rax,dword ptr [rcx+rax*4]"
        and str(add) == "add rax,rcx"
        and str(jump) == "jmp rax"
    ):
        return ()
    start = table.ip_rel_memory_address
    count = check.immediate(1) + 1
    data = image.read_function_bytes(
        virtual_address=start,
        requested_length=count * 4,
    )
    targets = tuple(
        start + n
        for n in unpack(
            f"<{count}i",
            data,
        )
    )
    if any(ip not in body for ip in targets):
        raise ValueError(f"{jump.ip:#x} 动画跳转表超出方法范围")
    return targets


def _this(*, image, body: dict[int, Instruction], register: int, before: int) -> bool:
    # RDX holds the receiver on entry. At a join keep only aliases shared by
    # all incoming paths. A return in an unrelated block must not kill one.
    entry = next(iter(body))
    incoming = {entry: {Register.RDX}}
    pending = [entry]
    while pending:
        ip = pending.pop()
        if ip == before:
            continue
        i = body[ip]
        aliases = incoming[ip].copy()
        flow = i.flow_control
        if flow in {FlowControl.CALL, FlowControl.INDIRECT_CALL}:
            aliases.difference_update(_VOLATILE)
        elif flow == FlowControl.NEXT:
            copy = (
                i.mnemonic == Mnemonic.MOV
                and i.op0_kind == OpKind.REGISTER
                and i.op1_register in aliases
                and RegisterExt.size(i.op0_register) == 8
            )
            aliases.difference_update(
                RegisterExt.full_register(used.register)
                for used in _INSTRUCTION_INFO.info(i).used_registers()
                if used.access in _WRITES
            )
            if copy:
                aliases.add(i.op0_register)
        elif flow not in {
            FlowControl.INDIRECT_BRANCH,
            FlowControl.CONDITIONAL_BRANCH,
            FlowControl.UNCONDITIONAL_BRANCH,
        }:
            continue
        if flow == FlowControl.INDIRECT_BRANCH:
            successors = _switch_targets(
                image=image,
                body=body,
                jump=i,
            )
        else:
            successors = [] if flow == FlowControl.UNCONDITIONAL_BRANCH else [i.next_ip]
        if flow in {FlowControl.CONDITIONAL_BRANCH, FlowControl.UNCONDITIONAL_BRANCH}:
            successors.append(i.near_branch_target)
        for successor in successors:
            if successor not in body:
                continue
            merged = aliases & incoming.get(successor, aliases)
            if incoming.get(successor) != merged:
                incoming[successor] = merged
                pending.append(successor)
    return register in incoming.get(before, ())


def _play(*, body, value, setter, start=None):
    """Follow a loaded R8D (or the address of a UInt32) to the first call."""
    pending = [
        (
            start if start is not None else value.next_ip,
            value.op0_register == Register.RAX,
        )
    ]
    seen = set()
    while pending:
        ip, indirect = pending.pop()
        if (ip, indirect) in seen or ip not in body:
            continue
        seen.add((ip, indirect))
        i = body[ip]
        if i.flow_control in {FlowControl.CALL, FlowControl.UNCONDITIONAL_BRANCH}:
            if not indirect and i.near_branch_target == setter:
                return i
            if i.flow_control == FlowControl.UNCONDITIONAL_BRANCH:
                pending.append((i.near_branch_target, indirect))
            continue
        if i.flow_control == FlowControl.CONDITIONAL_BRANCH:
            pending.append((i.near_branch_target, indirect))
        elif i.flow_control != FlowControl.NEXT:
            continue
        if indirect and str(i) == "mov r8d,[rax]":
            indirect = False
        elif _writes(
            instruction=i,
            register=Register.RAX if indirect else Register.R8,
        ):
            continue
        pending.append((i.next_ip, indirect))
    return None


def _operand(*, i, base, offset):
    return (
        i.memory_base == base
        and i.memory_index == Register.NONE
        and i.memory_displacement == offset
    )


class _Playback:
    def __init__(self, *, image, methods, records, scanner):
        self.image = image
        self.methods = methods
        self.records = records
        self.scanner = scanner
        self.setter = set_motion_address(records=records)
        self.bodies = {}
        self.dirs = _enum(
            records=records,
            owner=_DIRECTION,
        )
        if self.dirs != dict(NONE=-1, F=0, B=1, L=2, R=3, MAX=4):
            raise ValueError(f"{_DIRECTION} 方向枚举变化")

    def body(self, *, method):
        ip = method.function_address
        if ip not in self.bodies:
            size = _function_length(
                addresses=self.methods.function_addresses,
                address=ip,
                maximum=self.scanner.max_function_bytes,
            )
            data = self.image.read_function_bytes(
                virtual_address=ip,
                requested_length=size,
            )
            self.bodies[ip] = {
                i.ip: i
                for i in Decoder(
                    64,
                    data,
                    ip=ip,
                )
            }
        return self.bodies[ip]

    def implementations(self, *, owner, name):
        # A base implementation is reachable only when inherited or explicitly
        # invoked by the override. Never borrow a sibling's reader at the same offset.
        caller = None
        for cls in self.methods.lineage(type_name=owner):
            matches = [
                m
                for m in self.methods.target_methods.get(cls, ())
                if _method_base_name(method_name=m.method_name) == name
            ]
            if not matches:
                continue
            if len(matches) != 1:
                raise ValueError(f"{cls}.{name} 存在多个实现")
            method = matches[0]
            if caller is not None and not any(
                i.flow_control in {FlowControl.CALL, FlowControl.UNCONDITIONAL_BRANCH}
                and i.near_branch_target == method.function_address
                and _this(
                    image=self.image,
                    body=caller,
                    register=Register.RDX,
                    before=i.ip,
                )
                for i in caller.values()
            ):
                continue
            caller = self.body(method=method)
            yield method, caller

    def reader(self, *, owner, name, offset):
        for method, body in self.implementations(
            owner=owner,
            name=name,
        ):
            for i in body.values():
                if not (
                    i.op1_kind == OpKind.MEMORY
                    and i.memory_index == Register.NONE
                    and i.memory_displacement == offset
                    and (i.mnemonic, i.op0_register)
                    in {(Mnemonic.MOV, Register.R8D), (Mnemonic.LEA, Register.RAX)}
                    and _this(
                        image=self.image,
                        body=body,
                        register=i.memory_base,
                        before=i.ip,
                    )
                ):
                    continue
                play = _play(
                    body=body,
                    value=i,
                    setter=self.setter,
                )
                if play is not None:
                    return dict(
                        readerType=method.type_name,
                        readerMethod=method.method_name,
                        fieldReadAddress=hex(i.ip),
                        playAddress=hex(play.ip),
                        setMotionTarget=hex(self.setter),
                    )
        return None

    def hit(self, *, action, method, source, motion, proof):
        target = self.scanner.targets.find(
            scope=action.scope,
            motion_set_id=motion,
        )
        if target is None or not target.events:
            return None
        return MotionSetHit(
            action_class=method.type_name,
            method_name=method.method_name,
            function_address=method.function_address,
            instruction_address=source.ip,
            instruction_code=_code_name(code=source.code),
            immediate_operand=-1,
            target=target,
            variant_evidence=tuple(proof.items()),
        )


def _copy_to_base(*, ctx, owner, body, read):
    """Verify the selected field reaches this->_Motion and the base doEnter."""
    fields = ctx.methods.motion_fields(type_name=owner)
    address = read.next_ip
    visited = set()
    store = None
    while address in body and address not in visited:
        visited.add(address)
        i = body[address]
        if i.flow_control == FlowControl.UNCONDITIONAL_BRANCH:
            address = i.near_branch_target
            continue
        if store is None:
            if (
                i.op0_kind == OpKind.MEMORY
                and i.memory_base == read.memory_base
                and i.memory_index == Register.NONE
                and i.mnemonic == Mnemonic.MOV
                and i.op1_register == read.op0_register
            ):
                member = fields.get(i.memory_displacement)
                if member is None or member.name != "_Motion":
                    break
                store = i
            elif i.flow_control != FlowControl.NEXT or _writes(
                instruction=i,
                register=RegisterExt.full_register(read.op0_register),
            ):
                break
        elif i.op0_kind == OpKind.MEMORY and _operand(
            i=i,
            base=read.memory_base,
            offset=store.memory_displacement,
        ):
            break
        elif i.flow_control == FlowControl.CALL:
            for base, _ in ctx.implementations(
                owner=owner,
                name="doEnter",
            ):
                if (
                    base.function_address != i.near_branch_target
                    or base.type_name == owner
                ):
                    continue
                reader = ctx.reader(
                    owner=base.type_name,
                    name="doEnter",
                    offset=store.memory_displacement,
                )
                if reader:
                    return dict(
                        selectRead=hex(read.ip),
                        motionWrite=hex(store.ip),
                        baseCall=hex(i.ip),
                        **reader,
                    )
        elif i.flow_control not in {FlowControl.NEXT, FlowControl.CONDITIONAL_BRANCH}:
            break
        address = i.next_ip
    raise ValueError(f"{owner} 动画字段未传到父类播放调用")


def _direction_fields(*, ctx, owner, declaring):
    offset = _offset(
        records=ctx.records,
        owner=declaring,
        name="_SlashDir",
        expected=_DIRECTION,
    )
    method, body = next(
        ctx.implementations(
            owner=owner,
            name="doEnter",
        )
    )
    (write,) = (
        i
        for i in body.values()
        if i.mnemonic == Mnemonic.MOV
        and i.op0_kind == OpKind.MEMORY
        and i.memory_displacement == offset
        and i.op1_register == Register.EAX
        and _this(
            image=ctx.image,
            body=body,
            register=i.memory_base,
            before=i.ip,
        )
    )
    first = body[write.next_ip]
    cmp = body[first.next_ip]
    guard = body[cmp.next_ip]
    table = body[guard.next_ip]
    load = body[table.next_ip]
    add = body[load.next_ip]
    jump = body[add.next_ip]
    targets = _switch_targets(
        image=ctx.image,
        body=body,
        jump=jump,
    )
    if (
        str(first) != "inc eax"
        or cmp.op0_register != Register.EAX
        or len(targets) != ctx.dirs["MAX"] + 1
    ):
        raise ValueError(f"{owner} 方向索引或相对跳转表变化")
    start = table.ip_rel_memory_address
    choices = {}
    for direction, index in ctx.dirs.items():
        if direction == "MAX":
            continue
        read = body[targets[index + 1]]
        if not (
            read.mnemonic == Mnemonic.MOV
            and read.op0_register == Register.EAX
            and read.memory_base == write.memory_base
            and read.memory_index == Register.NONE
        ):
            raise ValueError(f"{owner} 方向 {direction} 动画字段读取变化")
        choices[read.memory_displacement] = dict(
            moveDirection=direction,
            directionValue=index,
            field=declaring + "._SlashDir",
            fieldStore=hex(write.ip),
            rangeCheck=hex(cmp.ip),
            tableAddress=hex(start),
            tableReference=hex(table.ip),
            selector=method.method_name,
            **_copy_to_base(
                ctx=ctx,
                owner=method.type_name,
                body=body,
                read=read,
            ),
        )
    return choices


def _landing(*, ctx, action, hits):
    records = ctx.records
    owner = action.class_name
    method, body = next(
        ctx.implementations(
            owner=owner,
            name="doEnter",
        )
    )
    support = _offset(
        records=records,
        owner="app.HunterCharacter",
        name="_HunterMotionSupporter",
        expected="app.HunterCharacter.cMotionSupporter",
    )
    basic = _offset(
        records=records,
        owner="app.HunterCharacter.cMotionSupporter",
        name="_BaseBasicMotionSeq",
        expected="app.motion_track.HunterBasic",
    )
    phase = _offset(
        records=records,
        owner="app.motion_track.HunterBasic",
        name="_MotionPhase",
        expected=_PHASE,
    )
    fields = ctx.methods.motion_fields(type_name=owner)
    sequence = list(body.values())
    (index,) = (
        k
        for k, i in enumerate(sequence)
        if i.mnemonic == Mnemonic.SETNE and i.op0_register == Register.R9L
    )
    get_support, get_basic, zero, test, _, start, neg, end, save1, save2 = sequence[
        index - 4 : index + 6
    ]
    play = _play(
        body=body,
        value=start,
        setter=ctx.setter,
    )
    if not (
        get_support.mnemonic == get_basic.mnemonic == Mnemonic.MOV
        and get_support.op0_register == get_basic.op0_register == Register.R8
        and _operand(
            i=get_support,
            base=Register.RAX,
            offset=support,
        )
        and _operand(
            i=get_basic,
            base=Register.R8,
            offset=basic,
        )
        and str(zero) == "xor r9d,r9d"
        and test.mnemonic == Mnemonic.CMP
        and _operand(
            i=test,
            base=Register.R8,
            offset=phase,
        )
        and test.immediate(1)
        == _enum(
            records=records,
            owner=_PHASE,
        )["PHASE_2"]
        and start.mnemonic == Mnemonic.LEA
        and start.op0_register == Register.R8D
        and start.memory_index == Register.R9
        and start.memory_base == Register.NONE
        and str(neg) == "neg r9d"
        and end.mnemonic == Mnemonic.OR
        and end.op0_register == Register.R9D
        and save1.mnemonic == save2.mnemonic == Mnemonic.MOV
        and save1.memory_base == save2.memory_base == Register.RDX
        and save1.op1_register == Register.R8D
        and save2.op1_register == Register.R9D
        and fields[save1.memory_displacement].name == "_StartMotionID"
        and fields[save2.memory_displacement].name == "_EndMotionID"
        and play
    ):
        raise ValueError(f"{owner} 动画阶段取值或播放调用变化")
    second = ctx.reader(
        owner=owner,
        name="doUpdate",
        offset=save2.memory_displacement,
    )
    if second is None:
        raise ValueError(f"{owner} 没有第二段动画读取")
    _, update = next(
        ctx.implementations(
            owner=owner,
            name="doUpdate",
        )
    )
    read = update[int(second["fieldReadAddress"], 16)]
    guard = next(
        i
        for i in update.values()
        if read.ip < i.ip < int(second["playAddress"], 16)
        and i.mnemonic == Mnemonic.CMP
        and i.op0_register == Register.R8D
    )
    if (
        guard.immediate(1) & 0xFFFFFFFF != 0xFFFFFFFF
        or update[guard.next_ip].mnemonic != Mnemonic.JE
        or _play(
            body=update,
            value=read,
            setter=ctx.setter,
            start=update[guard.next_ip].near_branch_target,
        )
        is not None
    ):
        raise ValueError(f"{owner} 第二段无效值检查变化")
    hits[:] = [h for h in hits if h.instruction_address != end.ip]
    for different in (0, 1):
        # setne -> zero/one. NEG broadcasts that bit before OR, disabling
        # the second motion when the incoming clip is not in PHASE_2.
        values = (
            start.memory_displacement + different * start.memory_index_scale,
            (end.immediate(1) | -different) & 0xFFFFFFFF,
        )
        for step, motion in enumerate(values, start=1):
            if motion == 0xFFFFFFFF:
                continue
            proof = dict(
                motionPhase="!=PHASE_2" if different else "PHASE_2",
                step=step,
                phaseCheck=hex(test.ip),
                startMotionSet=values[0],
                endMotionSet=values[1],
                otherStartMotionSet=start.memory_displacement
                + (1 - different) * start.memory_index_scale,
                fieldWriteAddress=hex(save1.ip if step == 1 else save2.ip),
                playAddress=hex(play.ip),
                setMotionTarget=hex(ctx.setter),
            )
            if step == 2:
                proof.update(second)
                proof["sentinelCheck"] = hex(guard.ip)
            hit = ctx.hit(
                action=action,
                method=method,
                source=start if step == 1 else end,
                motion=motion,
                proof=proof,
            )
            if hit:
                hits.append(hit)


def selection_conditions(*, evidence):
    """Conditions are alternatives. Keep each step paired with its own directions."""
    branches = [item.get("motionBranch", {}) for item in evidence]
    if not branches:
        return []
    if all("moveDirection" in branch for branch in branches):
        steps = {}
        for branch in branches:
            steps.setdefault(branch.get("step"), set()).add(branch["moveDirection"])
        return [
            {
                "kind": "motion_selection",
                "directions": [
                    d for d in ("NONE", "F", "B", "L", "R") if d in directions
                ],
                **({"step": step} if step is not None else {}),
            }
            for step, directions in sorted(steps.items(), key=lambda pair: pair[0] or 0)
        ]
    for keys in (("motionPhase", "step"), ("weaponMode",)):
        if all(branch.keys() >= set(keys) for branch in branches):
            values = {tuple(branch[key] for key in keys) for branch in branches}
            return [
                {
                    "kind": "motion_selection",
                    **dict(
                        zip(
                            keys,
                            choice,
                        )
                    ),
                }
                for choice in sorted(values)
            ]
    return []


def refine_playback(
    *, image, methods, records, actions, scanner, hits_by_action
) -> None:
    ctx = _Playback(
        image=image,
        methods=methods,
        records=records,
        scanner=scanner,
    )
    for action in actions:
        owner = action.class_name
        hits = hits_by_action[action]
        fields = records.get(owner, {}).get("fields", {})
        if {"_StartMotionID", "_EndMotionID", "_Phase"} <= fields.keys():
            _landing(
                ctx=ctx,
                action=action,
                hits=hits,
            )

        lanes = [(hit, dict(hit.field_evidence)) for hit in hits if hit.field_evidence]
        moves = [
            (hit, field) for hit, field in lanes if field["fieldName"].endswith("Mot")
        ]
        if moves:
            choices = _direction_fields(
                ctx=ctx,
                owner=owner,
                declaring=moves[0][1]["declaringType"],
            )
            sites = {hit.instruction_address for hit, _ in moves}
            hits[:] = [h for h in hits if h.instruction_address not in sites]
            for hit, field in moves:
                proof = choices[field["fieldOffset"]]
                hits.append(
                    replace(
                        hit,
                        variant_evidence=tuple(proof.items()),
                    )
                )
        for hit, field in lanes:
            if field["fieldName"].endswith("Mot"):
                continue
            if field["writeWidth"] != 16:
                continue
            reader = ctx.reader(
                owner=owner,
                name="doEnter",
                offset=field["fieldOffset"],
            ) or ctx.reader(
                owner=owner,
                name="doUpdate",
                offset=field["fieldOffset"],
            )
            if reader:
                hits[hits.index(hit)] = replace(
                    hit,
                    field_evidence=(*hit.field_evidence, *reader.items()),
                )
            else:
                hits.remove(hit)
