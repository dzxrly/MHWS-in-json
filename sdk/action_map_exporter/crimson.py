"""Trace Wp03's red-aura motion choices before assigning ActionGuide names."""

from dataclasses import replace

from iced_x86 import Code, Decoder, FlowControl, MemorySizeExt, Register, RegisterExt

from .action_data import ActionDataCatalog
from .il2cpp_methods import Il2CppMethodCatalog
from .mikiri import _BASE, _GUIDE_PATH, _SUPPORTER, _red_guide, _unique
from .models import ActionSeed, MotionSetHit
from .motion_fields import _WRITES
from .scanners import MotionSetScanner, _function_length, _INSTRUCTION_INFO
from .shared.native_validation import _method, _shape

_HANDLING = "app.cHunterWp03Handling"
_AURA = "app.Wp03Def.AURA_LEVEL"
_DIR = "ace.AceUtil.DIR2_FB"
_MOVE_BASE = "app.WpCommonActions.cWpMoveOn"
_FIRST = "app.Wp03Action.cSlash1"
_MOVES = {"app.Wp03Action.cWpMoveOn", "app.Wp03Action.cWpStepOn"}
_ACTIONS = {_FIRST, "app.Wp03Action.cSlash2", "app.Wp03Action.cSlash3", *_MOVES}
CRIMSON_TYPES = {*_ACTIONS, _BASE, _SUPPORTER, _MOVE_BASE, _HANDLING, _AURA, _DIR}


def _offset(records, owner, name, expected="System.UInt32"):
    field = records[owner]["fields"][name]
    if field["type"] != expected or "Static" in field["flags"]:
        raise ValueError(f"{owner}.{name} 应为 {expected} 实例字段")
    return int(
        field["offset_from_base"],
        base=16,
    )


def _u32(value):
    return value.to_bytes(
        length=4,
        byteorder="little",
    ).hex()


def _writes(i, register):
    return any(
        reg.access in _WRITES
        and RegisterExt.full_register(register=reg.register) == register
        for reg in _INSTRUCTION_INFO.info(instruction=i).used_registers()
    )


def _trace(scanner, records, owner):
    def method(
        type_name, name="doEnter", returns="ace.ActionDef.ENTER_RESULT", parameters=()
    ):
        return _method(
            records=records,
            identity=dict(
                type=type_name,
                method=name,
                parameters=list(parameters),
                parameterModifiers=[None] * len(parameters),
                returns=returns,
                implFlags="HasThis",
            ),
        )

    def decode(entry):
        data = scanner.image.read_function_bytes(
            virtual_address=entry,
            requested_length=_function_length(
                addresses=scanner.function_addresses,
                address=entry,
                maximum=scanner.max_function_bytes,
            ),
        )
        return list(
            Decoder(
                bitness=64,
                data=data,
                ip=entry,
            )
        )

    def unique(items, label):
        return _unique(
            items=items,
            label=label,
            owner=owner,
        )

    def check(start, end, expected):
        # Only compare the relevant instruction windows. RIP operands and
        # outgoing branches are checked against metadata or local labels below.
        shape, _, rip = _shape(
            image=scanner.image,
            address=start,
            length=end - start,
        )
        if shape != expected:
            raise ValueError(f"{owner}: 赤刃分支指令变化 {start:#x}")
        return rip

    def guard(code, index, moving=False):
        # The candidate in RAX must pass the exact handling class check
        # before the equality move into the instance argument (RDX or R9).
        rip = check(
            start=code[index - 5].ip,
            end=code[index].ip,
            expected=(
                "4c8b004d8b004531c94c3b05000000004c0f44c8"
                if moving
                else "488b08488b0931d2483b0d00000000480f44d0"
            ),
        )
        (address,) = rip.values()
        pointer = scanner.image.read_function_bytes(
            virtual_address=address,
            requested_length=8,
        )
        if int.from_bytes(
            pointer,
            byteorder="little",
        ) != int(
            records[_HANDLING]["address"],
            base=16,
        ):
            raise ValueError(f"{owner}: {_HANDLING} 类型守卫变化")

    entry = method(type_name=owner)
    code = decode(entry=entry)
    moving = owner in _MOVES
    base, field = (_MOVE_BASE, "_WpMoveOnMotion") if moving else (_BASE, "_Motion")
    motion = _offset(
        records=records,
        owner=base,
        name=field,
    )
    aura = _offset(
        records=records,
        owner=_HANDLING,
        name="<AuraLevel>k__BackingField",
        expected=_AURA,
    )
    red = records[_AURA]["fields"]["RED"]["default"]
    index = unique(
        items=(
            n
            for n, i in enumerate(code)
            if i.code == Code.CMP_RM32_IMM8
            and i.memory_displacement == aura
            and i.memory_base == (Register.R9 if moving else Register.RDX)
            and i.memory_index == Register.NONE
            and i.immediate8to32 == red
        ),
        label="AuraLevel == RED",
    )
    cmp = code[index]
    guard(
        code=code,
        index=index - int(moving),
        moving=moving,
    )
    setter = method(
        type_name=_SUPPORTER,
        name="setMotion",
        parameters=("System.UInt32", "System.Int32"),
        returns="System.Void",
    )
    target_code = decode(entry=method(type_name=_MOVE_BASE)) if moving else code
    end = unique(
        items=(
            n
            for n, i in enumerate(target_code)
            if i.code == Code.CALL_REL32_64 and i.near_branch_target == setter
        ),
        label="doEnter → setMotion",
    )
    call = target_code[end]
    reload = target_code[end - (2 if moving else 3)]
    join = target_code[end - (4 if moving else 5)].ip
    disp = _u32(value=motion)
    # Check both the supporter receiver and R8D up to the call.
    check(
        start=join,
        end=call.ip,
        expected=(
            f"488b4258488b9030040000448b86{disp}4531c9"
            if moving
            else f"488b4758488b9030040000448b87{disp}4889f14531c9"
        ),
    )
    this = Register.RSI if moving else Register.RDI
    copy = unique(
        items=(
            i
            for i in target_code[:end]
            if _writes(
                i=i,
                register=this,
            )
        ),
        label="this 寄存器",
    )
    if (
        copy.code != Code.MOV_RM64_R64
        or copy.op1_register != Register.RDX
        or any(
            i.flow_control != FlowControl.NEXT
            or _writes(
                i=i,
                register=Register.RDX,
            )
            for i in target_code
            if i.ip < copy.ip
        )
    ):
        raise ValueError(f"{owner}: doEnter 的 this 来源变化")
    info = dict(
        condition="AuraLevel == RED",
        auraField=_HANDLING + ".<AuraLevel>k__BackingField",
        auraOffset=aura,
        redValue=red,
        compareAddress=hex(cmp.ip),
        field=f"{base}.{field}",
        fieldOffset=motion,
        reloadAddress=hex(reload.ip),
        setMotionCall=hex(call.ip),
        setMotionTarget=hex(setter),
    )
    helper = None
    offsets = (0,)
    if moving:
        # SETE and MOV preserve ZF. CMOVE selects R8D only for RED.
        step = owner == "app.Wp03Action.cWpStepOn"
        pos = index + 2 + int(step)
        source, normal, select, store, _, jump = code[pos : pos + 6]
        check(
            start=code[index - 1].ip,
            end=cmp.ip,
            expected="31c0",
        )
        check(
            start=cmp.next_ip,
            end=source.ip,
            expected="0f94c0" + ("0f948200010000" if step else ""),
        )
        if (
            source.code != Code.MOV_R32_IMM32
            or source.op0_register != Register.R8D
            or normal.code != Code.MOV_R32_IMM32
            or normal.op0_register != Register.R9D
        ):
            raise ValueError(f"{owner}: CMOVE 的两个动作来源变化")
        check(
            start=select.ip,
            end=jump.ip,
            expected=f"450f44c844898a{disp}8982fc000000",
        )
        if (
            jump.code != Code.JMP_REL32_64
            or jump.near_branch_target != target_code[0].ip
            or any(
                i.flow_control != FlowControl.NEXT
                for i in code[:pos] + target_code[:end]
            )
            or any(
                _writes(
                    i=i,
                    register=Register.RDX,
                )
                for i in code[:pos]
            )
        ):
            raise ValueError(f"{owner}: 未确认同一实例尾调用 {_MOVE_BASE}.doEnter")
        info.update(
            selectAddress=hex(select.ip),
            baseEnter=hex(jump.near_branch_target),
        )
    else:
        branch = code[index + 1]
        allowed = {}
        if owner == _FIRST:
            pre = method(
                type_name=_HANDLING,
                name="isPreRedAura",
                returns="System.Boolean",
            )
            pos = unique(
                items=(
                    n
                    for n, i in enumerate(code)
                    if i.code == Code.CALL_REL32_64 and i.near_branch_target == pre
                ),
                label="isPreRedAura",
            )
            guard(
                code=code,
                index=pos - 3,
            )
            check(
                start=code[pos - 10].ip,
                end=code[pos - 8].ip,
                expected="4885c07400",
            )
            check(
                start=code[pos - 3].ip,
                end=code[pos].ip,
                expected="eb0231d24889f1",
            )
            check(
                start=code[pos].next_ip,
                end=code[pos + 3].ip,
                expected="84c00f8400000000",
            )
            nonred = code[pos + 2]
            direction = _offset(
                records=records,
                owner=owner,
                name="_SlashDir",
                expected=_DIR,
            )
            values = records[_DIR]["fields"]
            offsets = tuple(values[k]["default"] for k in ("NONE", "F", "B"))
            if (
                branch.code != Code.JE_REL8_64
                or branch.near_branch_target != code[pos + 3].ip
                or offsets != (0xFFFFFFFF, 0, 1)
            ):
                raise ValueError(f"{owner}: 红刃或方向枚举变化")
            # The unsigned check dir+1 <= 2 admits exactly NONE, F and B.
            # setSlashMot repeats the formula without the aura predicate.
            # Its raw immediate is corroboration, not another ordinary slash.
            helper_entry = method(
                type_name=owner,
                name="setSlashMot",
                returns="System.Void",
            )
            formula = decode(entry=helper_entry)
            source, store = code[pos + 7 : pos + 9]
            helper = formula[4]
            for block, operand in (
                (code[pos + 3 : pos + 9], "87"),
                (formula[:6], "82"),
            ):
                if block[3].near_branch_target != block[-1].next_ip:
                    raise ValueError(f"{owner}: 方向超出范围时未跳过写入")
                check(
                    start=block[0].ip,
                    end=block[-1].next_ip,
                    expected=(
                        f"8b{operand}{_u32(value=direction)}8d480183f9027700"
                        f"05{_u32(value=source.immediate32)}89{operand}{disp}"
                    ),
                )
            allowed = {
                branch.ip: code[pos + 3].ip,
                code[pos - 9].ip: code[pos - 2].ip,
                code[pos - 3].ip: code[pos - 1].ip,
                code[pos + 6].ip: store.next_ip,
            }
            offsets = (-1, 0, 1)
            info.update(
                condition="AuraLevel == RED || isPreRedAura()",
                preRedCall=hex(code[pos].ip),
                preRedTarget=hex(pre),
                directionField=owner + "._SlashDir",
                directionOffset=direction,
                baseMotionSetId=source.immediate32,
                helperAddAddress=hex(helper.ip),
            )
        else:
            nonred = branch
            source = store = code[index + 2]
            if (
                branch.code != Code.JNE_REL32_64
                or store.code != Code.MOV_RM32_IMM32
                or store.memory_base != this
                or store.memory_index != Register.NONE
                or store.memory_displacement != motion
            ):
                raise ValueError(f"{owner}: 未确认 RED 写入 {field}")
        # On the red path all exits skip the ordinary stores. They join
        # at the receiver load immediately preceding the R8D reload.
        other = nonred.near_branch_target
        if not copy.ip < cmp.ip < store.ip < other < join or not any(
            i.ip == other for i in code
        ):
            raise ValueError(f"{owner}: 普通分支入口变化")
        allowed[nonred.ip] = other
        for i in code[:end]:
            if i.ip >= other:
                break
            if (
                store.ip < i.ip
                and i.memory_base == this
                and i.memory_displacement < motion + 4
                and i.memory_displacement
                + MemorySizeExt.size(memory_size=i.memory_size)
                > motion
            ):
                raise ValueError(f"{owner}: 赤刃路径额外访问 {field}")
            if i.flow_control in (
                FlowControl.CONDITIONAL_BRANCH,
                FlowControl.UNCONDITIONAL_BRANCH,
            ):
                dest = i.near_branch_target
                if (
                    i.ip < cmp.ip
                    and dest <= code[index - 5].ip
                    or allowed.get(i.ip) == dest
                    or store.ip < i.ip
                    and dest == join
                ):
                    continue
                raise ValueError(f"{owner}: 赤刃分支跳转变化 {i.ip:#x}")
            if i.flow_control not in (
                FlowControl.NEXT,
                FlowControl.CALL,
                FlowControl.INDIRECT_CALL,
            ):
                raise ValueError(f"{owner}: 意外的控制转移 {i.ip:#x}")
        if not any(
            i.next_ip == other
            and i.code == Code.JMP_REL8_64
            and i.near_branch_target == join
            for i in code
        ):
            raise ValueError(f"{owner}: 赤刃分支未绕过普通动作")
    info["storeAddress"] = hex(store.ip)
    return entry, source, helper, offsets, info


def add_crimson_branches(
    *,
    catalog: ActionDataCatalog,
    scanner: MotionSetScanner,
    records: dict,
    methods: Il2CppMethodCatalog,
    hits_by_action: dict[ActionSeed, list[MotionSetHit]],
) -> None:
    for owner in sorted(_ACTIONS):
        action = _unique(
            items=(a for a in catalog.actions if a.class_name == owner),
            owner=owner,
            label="ActionParam",
        )
        if (_MOVE_BASE if owner in _MOVES else _BASE) not in methods.lineage(
            type_name=owner
        ):
            raise ValueError(f"{owner}: 动作基类变化")
        guide = _red_guide(
            catalog=catalog,
            action=action,
        )
        entry, source, helper, offsets, info = _trace(
            scanner=scanner,
            records=records,
            owner=owner,
        )
        hits = hits_by_action[action]

        def hit_at(instruction):
            return _unique(
                items=(
                    h
                    for h in hits
                    if h.action_class == owner
                    and h.instruction_address == instruction.ip
                    and h.target.motion_set_id == source.immediate32
                ),
                owner=owner,
                label=f"MotionSet {instruction.ip:#x}",
            )

        hit = hit_at(instruction=source)
        if hit.function_address != entry:
            raise ValueError(f"{owner}: 赤刃命中来源变化")
        if helper is not None:
            hits.remove(hit_at(instruction=helper))
        hits.remove(hit)
        info.update(
            sourcePath=_GUIDE_PATH,
            transitionAction=action.guide_id,
            redAuraAction=guide.guide_id,
        )
        for delta in offsets:
            motion_set = (source.immediate32 + delta) & 0xFFFFFFFF
            target = scanner.targets.find(
                scope=action.scope,
                motion_set_id=motion_set,
            )
            if target is None or not target.events:
                raise ValueError(
                    f"{owner}: 赤刃 MotionSet {motion_set:#x} 缺少攻击轨道"
                )
            if helper is not None:
                info["slashDir"] = delta
            hits.append(
                replace(
                    hit,
                    target=target,
                    variant_guide=guide,
                    variant_evidence=tuple(info.items()),
                )
            )
