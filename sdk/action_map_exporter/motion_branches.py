"""OBT playback paths that a scan of immediate operands alone cannot resolve."""

from __future__ import annotations

from dataclasses import replace

from iced_x86 import (
    Decoder,
    FlowControl,
    Instruction,
    Mnemonic,
    OpKind,
    Register,
    RegisterExt,
)

from .il2cpp_methods import Il2CppMethodCatalog, _method_base_name
from .models import ActionSeed, Il2CppMethod, MotionSetHit
from .motion_catalogs import MotionTargetCatalog
from .motion_fields import _WRITES
from .pe import PeImage
from .scanners import _code_name, _function_length, _INSTRUCTION_INFO

_MIKIRI = "app.Wp03Action.cMikiriSlash"
_M_START = "app.Wp05Action.cMStartBase"
_M_FIRST = "app.Wp05Action.cMStart1"

# Declaring type, reader and reviewed field-use offsets relative to the reader.
# No motion or collision IDs are inferred from the action name.
_READERS = {
    "app.WpCommonActions.cWallDashAttackBase": (
        "doUpdate",
        {"_JumpMotionID": 0x10B, "_FallMotionID": 0x185},
    ),
    "app.WpCommonActions.cGuardReaction_Block": (
        "doUpdate",
        {"_PushLoopMotion": 0x23D},
    ),
    "app.Wp03Action.cBoostRenzokuSlash": ("doEnter", {"_StartMotionID": 0x29}),
    "app.Wp04Action.cBounceAttackBase": (
        "doEnter",
        {
            "_Motion": 0x1EC,
            "_BoostMotion": 0x1D4,
            "_AfterMissMotion": 0x1A4,
            "_AfterMissBoostMotion": 0x191,
        },
    ),
    "app.Wp09Action.cWpFlyOn": (
        "doUpdate",
        {"_AttackMotionID": 0xAD, "_LoopMotionID": 0xD9},
    ),
    "app.WpGunActions.cJumpAttack": ("doEnter", {"_AttackMotionID": 0x33}),
}


def _method(*, methods: Il2CppMethodCatalog, owner: str, name: str) -> Il2CppMethod:
    matches = [
        m
        for m in methods.target_methods.get(owner, ())
        if _method_base_name(m.method_name) == name
    ]
    if len(matches) != 1:
        raise ValueError(f"无法唯一定位动画方法 {owner}.{name}")
    return matches[0]


def _body(
    *, methods: Il2CppMethodCatalog, image: PeImage, method: Il2CppMethod
) -> dict[int, Instruction]:
    start = method.function_address
    data = image.read_function_bytes(
        virtual_address=start,
        requested_length=_function_length(
            addresses=methods.function_addresses,
            address=start,
            maximum=4096,
        ),
    )
    return {i.ip - start: i for i in Decoder(64, data, ip=start)}


def _check(*, body: dict[int, Instruction], sites: dict[int, str]) -> None:
    # Match complete decoded operands, including field displacements and widths.
    for offset, expected in sites.items():
        actual = body.get(offset)
        if str(actual) != expected:
            raise ValueError(
                f"动画分支指令变化 {body[0].ip:#x}+{offset:#x}: {actual} (expected {expected})"
            )


def _play_address(
    *, body: dict[int, Instruction], read: Instruction, play_target: int
) -> int:
    # Follow the shared play block, including the backwards jump in cWpFlyOn
    # and the conditional, non-sentinel paths of cBounceAttackBase.
    start = body[0].ip
    pending = [(read.next_ip, read.mnemonic == Mnemonic.LEA)]
    seen = set()
    while pending:
        address, indirect = pending.pop()
        if (address, indirect) in seen:
            continue
        seen.add((address, indirect))
        inst = body.get(address - start)
        if inst is None:
            continue
        flow = inst.flow_control
        if flow == FlowControl.CALL:
            if not indirect and inst.near_branch_target == play_target:
                return inst.ip
            continue
        if flow in {FlowControl.CONDITIONAL_BRANCH, FlowControl.UNCONDITIONAL_BRANCH}:
            pending.append((inst.near_branch_target, indirect))
            if flow == FlowControl.UNCONDITIONAL_BRANCH:
                continue
        elif flow != FlowControl.NEXT:
            continue
        if indirect and str(inst) == "mov r8d,[rax]":
            indirect = False
        elif any(
            RegisterExt.full_register(reg.register)
            == (Register.RAX if indirect else Register.R8)
            and reg.access in _WRITES
            for reg in _INSTRUCTION_INFO.info(inst).used_registers()
        ):
            continue
        pending.append((inst.next_ip, indirect))
    raise ValueError(f"无法从动画字段读取 {read.ip:#x} 跟踪到播放调用")


def _field_playback(
    *, hit: MotionSetHit, play_target: int, methods: Il2CppMethodCatalog, image: PeImage
) -> MotionSetHit:
    field = dict(hit.field_evidence)
    owner = field["declaringType"]
    if field["writeWidth"] != 16 or owner not in _READERS:
        return hit
    name, offsets = _READERS[owner]
    offset = offsets.get(field["fieldName"])
    if offset is None:
        return hit
    method = _method(
        methods=methods,
        owner=owner,
        name=name,
    )
    body = _body(
        methods=methods,
        image=image,
        method=method,
    )
    read = body.get(offset)
    if not (
        read is not None
        and read.op1_kind == OpKind.MEMORY
        and read.memory_displacement == field["fieldOffset"]
        and read.memory_index == Register.NONE
        and read.memory_base in {Register.RDI, Register.RSI}
        and any(
            inst.mnemonic == Mnemonic.MOV
            and inst.op0_register == read.memory_base
            and inst.op1_register == Register.RDX
            for pos, inst in body.items()
            if pos < offset
        )
        and (read.mnemonic, read.op0_register)
        in {(Mnemonic.MOV, Register.R8D), (Mnemonic.LEA, Register.RAX)}
    ):
        raise ValueError(f"动画字段读取变化 {owner}.{field['fieldName']} +{offset:#x}")
    play = _play_address(
        body=body,
        read=read,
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


def _mikiri(
    *, methods: Il2CppMethodCatalog, image: PeImage, play_target: int
) -> tuple[Il2CppMethod, Instruction, int]:
    method = _method(
        methods=methods,
        owner=_MIKIRI,
        name="doEnter",
    )
    body = _body(
        methods=methods,
        image=image,
        method=method,
    )
    field = methods.motion_fields(type_name=_MIKIRI).get(0xF8)
    if field is None or field.name != "_Motion":
        raise ValueError("cMikiriSlash._Motion 布局变化")
    # _Motion = base + (_IsRed << 6). The immediate scanner already sees base.
    _check(
        body=body,
        sites={
            0xB: "mov rdi,rdx",
            0x163: "movzx eax,byte ptr [rdi+117h]",
            0x16A: "cmp eax,1",
            0x16D: "mov ebx,7",
            0x172: "sbb ebx,0",
            0x175: "shl eax,6",
            0x178: "add eax,140E2h",
            0x188: "mov [rdi+0F8h],eax",
            0x37E: "mov r8d,[rdi+0F8h]",
            0x38B: f"call {play_target:016X}h",
        },
    )
    add = body[0x178]
    return method, add, add.immediate(1) + (1 << body[0x175].immediate(1))


def _music_start(
    *,
    action: ActionSeed,
    play_target: int,
    methods: Il2CppMethodCatalog,
    image: PeImage,
    hits: list[MotionSetHit],
    lineage: tuple[str, ...],
) -> tuple[Il2CppMethod, Instruction, int] | None:
    base = _method(
        methods=methods,
        owner=_M_START,
        name="doEnter",
    )
    body = _body(
        methods=methods,
        image=image,
        method=base,
    )
    field = methods.motion_fields(type_name=action.class_name).get(0x10C)
    if field is None or field.name != "_StartMotionID":
        raise ValueError("cMStartBase._StartMotionID 布局变化")
    _check(
        body=body,
        sites={
            0x13: "mov rdi,rdx",
            0x42: "call qword ptr [rax+108h]",
            0x10B: "cmp byte ptr [rdi+120h],0",
            0x112: f"jne near ptr {base.function_address + 0x737:016X}h",
            0x4F0: "mov eax,[rdi+10Ch]",
            0x540: "mov r8d,[rdi+10Ch]",
            0x54D: f"call {play_target:016X}h",
            0x737: "mov dword ptr [rdi+10Ch],14162h",
            0x74B: f"jmp near ptr {base.function_address + 0x4F0:016X}h",
            0x9E1: "cmp dword ptr [rax+264h],1",
            0x9E8: f"jne near ptr {base.function_address + 0x4DE:016X}h",
            0x9EE: "cmp byte ptr [rdi+122h],0",
            0x9F5: f"je near ptr {base.function_address + 0xAB7:016X}h",
            0x9FB: "mov dword ptr [rdi+10Ch],14120h",
            0xA05: f"jmp near ptr {base.function_address + 0x4F0:016X}h",
            0xAB7: "mov dword ptr [rdi+10Ch],1410Bh",
            0xAC1: f"jmp near ptr {base.function_address + 0x4F0:016X}h",
        },
    )
    landing, neutral, pre_back = body[0x737], body[0xAB7], body[0x9FB]
    setter_owner = _M_FIRST if _M_FIRST in lineage else action.class_name
    setter = _method(
        methods=methods,
        owner=setter_owner,
        name="setMStartCount",
    )
    setter_body = _body(
        methods=methods,
        image=image,
        method=setter,
    )
    count = setter_body[0x39]
    if (
        count.code != neutral.code
        or count.memory_base != Register.RAX
        or count.memory_displacement != 0x264
    ):
        raise ValueError(f"{setter_owner}.setMStartCount 写入变化")
    ctor = _method(
        methods=methods,
        owner=action.class_name,
        name=".ctor",
    )
    init = _body(
        methods=methods,
        image=image,
        method=ctor,
    )
    base_ctor = _method(
        methods=methods,
        owner=_M_START,
        name=".ctor",
    )
    if _M_FIRST not in lineage:
        # cMStart2/3 call the base constructor without setting _IsJumpToLand.
        # Their count skips both sides of the _IsPreBackAttack test.
        _check(
            body=init,
            sites={
                0xC: f"call {base_ctor.function_address:016X}h",
                0x11: "mov rcx,rdi",
                0x14: "mov rdx,rsi",
                0x17: "add rsp,28h",
            },
        )
        if count.immediate(1) == body[0x9E1].immediate(1):
            raise ValueError(f"{setter_owner}.setMStartCount 分支变化")
        skipped = {landing.ip, neutral.ip, pre_back.ip}
        hits[:] = [
            h
            for h in hits
            if h.function_address != base.function_address
            or h.instruction_address not in skipped
        ]
        return None
    first = _method(
        methods=methods,
        owner=_M_FIRST,
        name="doEnter",
    )
    _check(
        body=_body(
            methods=methods,
            image=image,
            method=first,
        ),
        sites={
            0x156: f"jmp near ptr {base.function_address:016X}h",
        },
    )
    if (
        ctor.function_address
        == _method(
            methods=methods,
            owner=_M_FIRST,
            name=".ctor",
        ).function_address
    ):
        _check(
            body=init,
            sites={7: f"jmp near ptr {base_ctor.function_address:016X}h"},
        )
    else:
        # Derived constructors preserve this in RSI and true in BL across
        # the base call. The actual written flag determines the entry path.
        _check(
            body=init,
            sites={
                6: "mov rsi,rdx",
                9: "mov bl,1",
                0x11: f"call {base_ctor.function_address:016X}h",
            },
        )
        flag = str(init[0x16])
        if flag == "mov [rsi+120h],bl":
            return base, landing, landing.immediate(1)
        if flag == "mov [rsi+128h],bl":
            # _IsFrontOnly forces direction zero.
            _check(
                body=body,
                sites={
                    0x258: "cmp byte ptr [rdi+128h],0",
                    0x25F: f"jne near ptr {base.function_address + 0x6DE:016X}h",
                    0x6DE: "xor ebx,ebx",
                    0x6E0: f"jmp near ptr {base.function_address + 0x338:016X}h",
                    0x338: "mov [rdi+114h],ebx",
                },
            )
            return None
        _check(
            body=init,
            sites={0x16: "mov [rsi+129h],bl"},
        )
        # cWpMoveSpOn shares the fixed-N constructor but inherits its entry
        # from cWpSpOn. Only recover the reviewed sliding override here.
        if action.class_name != "app.Wp05Action.cWpSlidingSpOn":
            return None
        entry = _method(
            methods=methods,
            owner=action.class_name,
            name="doEnter",
        )
        _check(
            body=_body(
                methods=methods,
                image=image,
                method=entry,
            ),
            sites={
                0x261: f"jmp near ptr {first.function_address:016X}h",
            },
        )

    # _IsFixedN forces _Dir = N (4). Ordinary cMStart1 can also select N.
    # Verify the relative jump table entry for N and the count/pre-back gates.
    _check(
        body=body,
        sites={
            0x34D: "cmp byte ptr [rdi+129h],0",
            0x354: f"jne near ptr {base.function_address + 0x8C2:016X}h",
            0x391: "mov ecx,[rdi+114h]",
            0x399: f"jne near ptr {base.function_address + 0x8D6:016X}h",
            0x8C2: "mov dword ptr [rdi+114h],4",
            0x8D6: "dec ecx",
            0x8D8: "cmp ecx,4",
            0x8E8: "movsxd rcx,dword ptr [rax+rcx*4]",
            0x8EC: "add rcx,rax",
            0x8EF: "jmp rcx",
        },
    )
    table = body[0x8E1].ip_rel_memory_address
    slot = image.read_rdata(
        address=table + (4 - 1) * 4,
        size=4,
    )
    if (
        len(slot) != 4
        or table
        + int.from_bytes(
            bytes=slot,
            byteorder="little",
            signed=True,
        )
        != base.function_address + 0x99A
    ):
        raise ValueError("cMStartBase.doEnter 方向 N 跳转表变化")
    if count.immediate(1) != body[0x9E1].immediate(1):
        raise ValueError(f"{setter_owner}.setMStartCount 分支变化")
    return base, neutral, neutral.immediate(1)


def refine_motion_hits(
    *,
    action: ActionSeed,
    play_target: int,
    hits: list[MotionSetHit],
    methods: Il2CppMethodCatalog,
    targets: MotionTargetCatalog,
    image: PeImage,
) -> list[MotionSetHit]:
    result = [
        (
            _field_playback(
                hit=hit,
                play_target=play_target,
                methods=methods,
                image=image,
            )
            if hit.field_evidence
            else hit
        )
        for hit in hits
    ]
    if action.class_name == _MIKIRI:
        branch = _mikiri(
            play_target=play_target,
            methods=methods,
            image=image,
        )
    elif _M_START in (lineage := methods.lineage(type_name=action.class_name)):
        branch = _music_start(
            play_target=play_target,
            action=action,
            methods=methods,
            image=image,
            hits=result,
            lineage=lineage,
        )
    else:
        return result
    if branch is not None:
        method, instruction, value = branch
        target = targets.find(
            scope=action.scope,
            motion_set_id=value,
        )
        if target is not None:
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
