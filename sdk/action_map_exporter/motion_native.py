"""Locate the motion filter, playback and Dark Wave evidence in this export."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import struct

from iced_x86 import Code, Formatter, FormatterSyntax, Mnemonic, Register

from .direct_shells import _calls
from .motion_branches import branch_addresses
from .motion_playback import _operand, _this, _writes
from .shared.native_validation import _method, _shape
from .shell_trigger_common import NativeCodeCache, find_enum_values, find_field_offset

_CHARGE = "app.Wp00Action.cChargeAttackBase"
_HANDLING = "app.cHunterWp00Handling"
_LEVEL = "app.Wp00Def.CHARGE_LEVEL"
_FILTER = "app.MOTION_SEQUENCE_FILTER_ID"
_SUPPORT = "app.HunterCharacter.cMotionSupporter"
_HUNTER = "app.HunterCharacter"
_WEAPON = "app.cHunterWeaponHandlingBase"
_ENHANCED = "app.Wp00Action.cSpiritVerticalSlash2"
_BOOL = "System.Boolean"
_UINT = "System.UInt32"
_ENTER = "ace.ActionDef.ENTER_RESULT"
_UPDATE = "ace.ActionDef.UPDATE_RESULT"

_DARK_WAVE = (
    "app.Wp00Action.cVerticalSlash",
    "app.Wp00Action.cStrongVerticalSlash",
    _ENHANCED,
    "app.Wp00Action.cSpiritVerticalSlashLv4",
)

EXTRA_TYPES = {
    *_DARK_WAVE,
    _CHARGE,
    _HANDLING,
    _LEVEL,
    _SUPPORT,
    _HUNTER,
    _WEAPON,
    "app.CharacterBase",
    "app.PlayerCommonAction.cHunterActionSingleMotionBase",
    "app.cSetMotionID",
    "app.ColliderSwitcher",
    "app.motion_track.AttackCollision",
    "app.mcActiveSkillController",
    "app.HunterDef.ACTIVE_SKILL",
    "app.cMotionSequenceFilterManager",
    "app.Wp00Def",
    "app.HunterDef.Skill",
    "app.cHunterSkill",
    "app.cHunterActionBase",
    "app.motion_track.HunterBasic",
    "app.Weapon",
    "app.Wp00_MotSeqFilter",
    "app.WpCommon_MotSeqFilter",
}


@dataclass(frozen=True, slots=True)
class MotionProof:
    mantle: tuple[str, ...]
    charge: tuple[str, ...]
    enhanced: str
    branches: dict[tuple[str, int], tuple[str, tuple[str, ...]]]
    dark_wave: dict[tuple[str, int], dict[str, str]]


class _Native:
    def __init__(self, *, code_cache, records):
        self.image = code_cache.image
        self.records = records
        self.cache = code_cache
        self.formatter = Formatter(FormatterSyntax.INTEL)
        self.formatter.hex_prefix = "0x"
        self.formatter.hex_suffix = ""
        self.formatter.uppercase_hex = False
        self.formatter.show_branch_size = False
        self.formatter.branch_leading_zeros = False

    def method(self, *, owner, name, params=(), returns="System.Void", static=False):
        return _method(
            records=self.records,
            identity=dict(
                type=owner,
                method=name,
                parameters=list(params),
                parameterModifiers=[None] * len(params),
                returns=returns,
                implFlags="" if static else "HasThis",
            ),
        )

    def body(self, *, owner, name, returns="System.Void", params=(), static=False):
        return self.cache.decode(
            address=self.method(
                owner=owner,
                name=name,
                params=params,
                returns=returns,
                static=static,
            )
        )

    def field(self, *, owner, name, expected=_BOOL):
        return find_field_offset(
            records=self.records,
            type_name=owner,
            field_name=name,
            expected_type=expected,
        )

    def site(self, *, code, pattern):
        """Match whole adjacent instructions. Branch destinations are checked by callers."""
        matches = []
        for index in range(len(code) - len(pattern) + 1):
            for pos, expected in enumerate(pattern, start=index):
                i = code[pos]
                if (
                    self.formatter.format(i)
                    if isinstance(expected, str)
                    else i.mnemonic
                ) != expected:
                    break
            else:
                matches.append(code[index : index + len(pattern)])
        if len(matches) != 1:
            raise ValueError(
                f"动画指令序列应唯一，方法 {code[0].ip:#x}，匹配 {len(matches)} 项 {pattern}"
            )
        return matches[0]


def _sequence_selection(*, native):
    # No IL2CPP symbol exists for this routine or its direct callers. Match the
    # complete unwind-bounded routine, including BT/JB and the single-slot
    # replacement. Resolve its multi-slot insertion call and verify that whole
    # helper too. Only external transfers and RIP displacements are masked.
    path = Path(__file__).parent / "data" / "motion_sequence.json"
    shapes = json.loads(s=path.read_text(encoding="utf8"))
    selection = bytes.fromhex(shapes["sequenceSelection"])
    prepend = bytes.fromhex(shapes["prepend"])
    matches = []
    for start, end in native.cache.unwind_ranges:
        if end - start != len(selection):
            continue
        shape, branches, _ = _shape(
            image=native.image,
            address=start,
            length=end - start,
        )
        if shape == shapes["sequenceSelection"]:
            matches.append((start, branches))
    if len(matches) != 1:
        raise ValueError(f"动画序列选择函数应唯一，实际匹配 {len(matches)} 项")
    start, branches = matches[0]
    # The taken bit-test branch passes the new clip by reference.
    code = native.cache.decode(address=start)
    *_, branch = native.site(
        code=code,
        pattern=("movzx eax,word ptr [rax+0x40]", "bt eax,edi", Mnemonic.JB),
    )
    shift, *_, call = native.site(
        code=code,
        pattern=(
            "shl rdi,5",
            "add rdi,r15",
            "lea rdx,[rsp+0x28]",
            "mov [rdx],r13",
            "mov rcx,rdi",
            Mnemonic.CALL,
        ),
    )
    target = branches.get(call.ip - start)
    if (
        branch.near_branch_target != shift.ip
        or target is None
        or (target, target + len(prepend)) not in native.cache.unwind_ranges
        or _shape(
            image=native.image,
            address=target,
            length=len(prepend),
        )[0]
        != shapes["prepend"]
    ):
        raise ValueError("动画序列插入分支或被调函数变化")


def _attack_group(*, native):
    code = native.body(
        owner=_SUPPORT,
        name="evMotionTrack_AttackCollision",
        params=(
            "app.motion_track.AttackCollision_PlBody",
            "ace.MOTION_SEQUENCE_UPDATER_ARGS",
        ),
    )
    index = native.field(
        owner="app.ColliderSwitcher",
        name="_AttackResourceIndex",
        expected=_UINT,
    )
    request = native.field(
        owner="app.motion_track.AttackCollision",
        name="_RequestSetID",
        expected=_UINT,
    )
    activate = native.method(
        owner="app.ColliderSwitcher",
        name="activateAttack",
        params=(
            _UINT,
            _UINT,
            "System.Nullable`1<System.Boolean>",
            "app.Hit.HIT_ID_GROUP",
            "System.Nullable`1<System.Single>",
            "System.Nullable`1<System.Single>",
            _BOOL,
            "System.Int32",
        ),
    )
    (write,) = native.site(
        code=code,
        pattern=(f"mov dword ptr [rax+{index:#x}],1",),
    )
    (read,) = native.site(
        code=code,
        pattern=(f"mov r8d,[rdx+{index:#x}]",),
    )
    (key,) = native.site(
        code=code,
        pattern=(f"mov r9d,[r8+{request:#x}]",),
    )
    (call,) = native.site(
        code=code,
        pattern=(f"call {activate:#x}",),
    )
    if not write.ip < key.ip < read.ip < call.ip:
        raise ValueError("Player 攻击组选择与激活调用顺序变化")


def _filter_slots(*, native, owner, first, filters):
    # These initializers copy arrays of (PageNo, FilterNo) pairs. Bind each
    # static field to its slot using this build's relative field layout.
    init = native.body(
        owner=owner,
        name=".cctor",
        static=True,
    )
    if not (
        init[0].mnemonic == init[1].mnemonic == Mnemonic.VMOVAPS
        and init[0].op0_register == init[1].op1_register == Register.YMM0
        and init[0].is_ip_rel_memory_operand
        and init[1].is_ip_rel_memory_operand
    ):
        raise ValueError(f"{owner} 过滤表初始化变化")
    fields = native.records[owner]["fields"]
    base = init[1].ip_rel_memory_address - int(
        fields[first]["offset_from_base"],
        base=16,
    )
    result = {}
    for name, bit in filters.items():
        field = fields[name]
        address = base + int(
            field["offset_from_base"],
            base=16,
        )
        data = native.image.read_function_bytes(
            virtual_address=address,
            requested_length=8,
        )
        if (
            field["type"] != _FILTER
            or "Static" not in field["flags"]
            or struct.unpack(
                "<II",
                data,
            )
            != (0, bit)
        ):
            raise ValueError(f"{owner}.{name} 过滤位变化")
        result[name] = address
    return result


def _filter_manager(*, native):
    params = (_FILTER, _BOOL, "System.Int32")
    add = native.method(
        owner="app.cMotionSequenceFilterManager",
        name="addMotionSequenceFilter",
        params=params,
    )
    # Resolve the effective native receiver displacement from the character
    # wrapper. It differs from the reflected base-class field in this build.
    wrapper = native.body(
        owner="app.CharacterBase",
        name="addMotionSequenceFilter",
        params=params,
    )
    _, load, *_ = native.site(
        code=wrapper,
        pattern=(
            "mov r10,[r8]",
            Mnemonic.MOV,
            Mnemonic.LEA,
            "mov [r8],r10",
            "mov [rsp+0x20],eax",
            f"call {add:#x}",
        ),
    )
    if native.formatter.format(load) != f"mov rdx,[rdx+{load.memory_displacement:#x}]":
        raise ValueError("角色动画过滤器管理对象来源变化")
    return add, load.memory_displacement


def _mantle(*, native, add, manager):
    owner = "app.WpCommon_MotSeqFilter"
    slot = _filter_slots(
        native=native,
        owner=owner,
        first="AimMoveBackLand",
        filters={"Active_ASkill005": 21},
    )["Active_ASkill005"]
    code = native.body(
        owner=_WEAPON,
        name="update",
    )
    hunter = native.field(
        owner=_WEAPON,
        name="<Hunter>k__BackingField",
        expected=_HUNTER,
    )
    weapon_on = native.field(
        owner=_HUNTER,
        name="_IsWeaponOn",
    )
    active = "app.HunterDef.ACTIVE_SKILL"
    check = native.method(
        owner="app.mcActiveSkillController",
        name="isWearActiveMantle",
        params=(active,),
        returns=_BOOL,
    )
    if (
        find_enum_values(
            records=native.records,
            enum_type=active,
        )["A_SKILL_005"]
        != 4
    ):
        raise ValueError("A_SKILL_005 枚举变化")
    _, gate, skip = native.site(
        code=code,
        pattern=(
            f"mov rax,[rsi+{hunter:#x}]",
            f"cmp byte ptr [rax+{weapon_on:#x}],0",
            Mnemonic.JE,
        ),
    )
    _, call, _, branch = native.site(
        code=code,
        pattern=("mov r8d,4", f"call {check:#x}", "test al,al", Mnemonic.JNE),
    )
    start, *_, register = native.site(
        code=code,
        pattern=(
            f"mov rax,[rsi+{hunter:#x}]",
            f"mov rcx,[{slot:#x}]",
            f"mov rdx,[rax+{manager:#x}]",
            "lea rbx,[rsp+0x38]",
            "mov [rbx],rcx",
            "mov dword ptr [rsp+0x20],0",
            "mov rcx,rdi",
            "mov r8,rbx",
            "xor r9d,r9d",
            f"call {add:#x}",
        ),
    )
    if not (
        gate.ip < call.ip
        and skip.near_branch_target == branch.next_ip
        and branch.near_branch_target == start.ip
    ):
        raise ValueError("衣装动画过滤条件分支变化")
    return hex(gate.ip), hex(call.ip), hex(register.ip)


def _charge_filters(*, native, update, level, add, manager):
    slots = _filter_slots(
        native=native,
        owner="app.Wp00_MotSeqFilter",
        first="ChargeLv0",
        filters={**{f"ChargeLv{n}": n for n in range(5)}, "SpiritSlashEnhanced": 9},
    )
    levels = find_enum_values(
        records=native.records,
        enum_type=_LEVEL,
    )
    if any(levels[f"LV{n}"] != n for n in range(5)):
        raise ValueError("大剑蓄力等级枚举变化")
    selector = native.method(
        owner="app.Wp00Def",
        name="getMotSeqFilterID_ChageLv",
        params=(_LEVEL,),
        returns=_FILTER,
        static=True,
    )
    leaf = native.cache.decode(address=selector)
    # The out-of-range case selects LV0. LV1..LV4 index a relocated
    # four-pointer table in .rdata.
    block = native.site(
        code=leaf,
        pattern=(
            "mov rax,rcx",
            "dec r8d",
            "cmp r8d,3",
            Mnemonic.JA,
            "movsxd rcx,r8d",
            Mnemonic.LEA,
            "mov rcx,[rdx+rcx*8]",
            Mnemonic.JMP,
            f"lea rcx,[{slots['ChargeLv0']:#x}]",
            "mov rcx,[rcx]",
            "mov [rax],rcx",
            "ret",
        ),
    )
    table = block[5]
    if not (
        block[0].ip == selector
        and block[3].near_branch_target == block[8].ip
        and block[7].near_branch_target == block[9].ip
        and table.is_ip_rel_memory_operand
        and table.op0_register == Register.RDX
    ):
        raise ValueError("大剑蓄力过滤表分派变化")
    data = native.image.read_rdata(
        address=table.ip_rel_memory_address,
        size=32,
    )
    pointers = struct.unpack(
        "<4Q",
        data,
    )
    if any(
        native.image.rva(address=p) != native.image.rva(address=slots[f"ChargeLv{n}"])
        for n, p in enumerate(pointers, start=1)
    ):
        raise ValueError("大剑蓄力过滤表引用变化")
    calls = native.site(
        code=update,
        pattern=(
            f"mov r8d,[rax+{level:#x}]",
            "lea rbx,[rsp+0x90]",
            "mov rcx,rbx",
            "mov rdx,rdi",
            f"call {selector:#x}",
            "mov rax,[rbx]",
            f"mov rdx,[r14+{manager:#x}]",
            "mov [rbx],rax",
            "mov dword ptr [rsp+0x20],0",
            "lea r8,[rsp+0x90]",
            "mov rcx,rdi",
            "xor r9d,r9d",
            f"call {add:#x}",
        ),
    )
    flag = native.field(
        owner=_HANDLING,
        name="_IsSpiritSlashEnhanced",
    )
    chara = native.field(
        owner="app.cHunterActionBase",
        name="<Chara>k__BackingField",
        expected=_HUNTER,
    )
    _, skip, *_, register = native.site(
        code=native.body(
            owner=_ENHANCED,
            name="doUpdate",
            returns=_UPDATE,
        ),
        pattern=(
            f"cmp byte ptr [rax+{flag:#x}],0",
            Mnemonic.JE,
            f"mov rax,[rsi+{chara:#x}]",
            f"mov rcx,[{slots['SpiritSlashEnhanced']:#x}]",
            f"mov rdx,[rax+{manager:#x}]",
            "lea rbx,[rsp+0x28]",
            "mov [rbx],rcx",
            "xor ebp,ebp",
            "mov [rsp+0x20],ebp",
            "mov rcx,rdi",
            "mov r8,rbx",
            "xor r9d,r9d",
            f"call {add:#x}",
        ),
    )
    if skip.near_branch_target <= register.ip:
        raise ValueError("大剑强化过滤条件变化")
    return (hex(calls[4].ip), hex(calls[-1].ip)), hex(register.ip)


def _dark_wave(*, native, update, level):
    enable = native.field(
        owner=_CHARGE,
        name="_EnableDarkBladeSkill",
    )
    active = native.field(
        owner=_CHARGE,
        name="_DarkWaveSkillActive",
    )
    enter = native.body(
        owner=_CHARGE,
        name="doEnter",
        returns=_ENTER,
    )
    skill_type = "app.HunterDef.Skill"
    check = native.method(
        owner="app.cHunterSkill",
        name="checkSkillActive",
        params=(skill_type,),
        returns=_BOOL,
    )
    skill = find_enum_values(
        records=native.records,
        enum_type=skill_type,
    )["HunterSkill_240"]
    _, disabled, charge, qualified = native.site(
        code=enter,
        pattern=(
            f"cmp byte ptr [rsi+{enable:#x}],0",
            Mnemonic.JE,
            f"cmp dword ptr [rbx+{level:#x}],3",
            Mnemonic.JGE,
        ),
    )
    _, test, _, inactive, _, done = native.site(
        code=enter,
        pattern=(
            f"mov r8d,{skill:#x}",
            f"call {check:#x}",
            "test al,al",
            Mnemonic.JE,
            f"mov byte ptr [rsi+{active:#x}],1",
            Mnemonic.JMP,
        ),
    )
    skill_path = [i for i in enter if i.ip >= qualified.near_branch_target]
    if not (
        disabled.near_branch_target
        == qualified.next_ip
        == inactive.near_branch_target
        == done.near_branch_target
        and skill_path
        and skill_path[0].ip == qualified.near_branch_target
        and [
            skill_path[n].ip
            for n in _calls(
                code=skill_path,
                targets={check},
            )
        ]
        == [test.ip]
    ):
        raise ValueError("DARK_WAVE 蓄力和技能判定分支变化")

    chara = native.field(
        owner="app.cHunterActionBase",
        name="<Chara>k__BackingField",
        expected=_HUNTER,
    )
    supporter = native.field(
        owner=_HUNTER,
        name="_HunterMotionSupporter",
        expected=_SUPPORT,
    )
    basic = native.field(
        owner=_SUPPORT,
        name="_BaseBasicMotionSeq",
        expected="app.motion_track.HunterBasic",
    )
    shoot = native.field(
        owner="app.motion_track.HunterBasic",
        name="_ShootTrg",
    )
    # Consume and clear the exact HunterBasic trigger, distinct from UC.
    first, *_, trigger, _, skip = native.site(
        code=update,
        pattern=(
            f"mov rax,[rsi+{chara:#x}]",
            f"mov rax,[rax+{supporter:#x}]",
            f"mov rax,[rax+{basic:#x}]",
            f"add rax,{shoot:#x}",
            "and rax,r12",
            "cmp byte ptr [rax],0",
            "mov byte ptr [rax],0",
            Mnemonic.JE,
        ),
    )
    _, enabled = native.site(
        code=update,
        pattern=(f"cmp byte ptr [rsi+{active:#x}],0", f"jne {first.ip:#x}"),
    )
    create = native.method(
        owner="app.Weapon",
        name="createShell",
        returns="ace.ShellBase",
        params=(
            "System.Int32",
            "app.cShellShootingInfo",
            "System.Action`1<ace.ShellBase>",
        ),
    )
    index, _, call, after = native.site(
        code=update,
        pattern=("mov r8d,1", "mov r9,rbx", f"call {create:#x}", Mnemonic.JMP),
    )
    shell_path = [i for i in update if i.ip >= skip.next_ip]
    if not (
        enabled.next_ip == skip.near_branch_target == after.near_branch_target
        and [
            shell_path[n].ip
            for n in _calls(
                code=shell_path,
                targets={create},
            )
        ]
        == [call.ip]
    ):
        raise ValueError("DARK_WAVE 触发器与弹体创建分支变化")
    common = dict(
        chargeCheckAddress=hex(charge.ip),
        skillCheckAddress=hex(test.ip),
        shootTriggerAddress=hex(trigger.ip),
        shellIndexAddress=hex(index.ip),
        createShellAddress=hex(call.ip),
    )
    result = {}
    setter = native.field(
        owner="app.PlayerCommonAction.cHunterActionSingleMotionBase",
        name="_SetMotionID",
        expected="app.cSetMotionID",
    )
    motion = native.field(
        owner="app.cSetMotionID",
        name="_MotionSetID",
        expected="System.UInt64",
    )
    for owner in _DARK_WAVE:
        ctor = native.body(
            owner=owner,
            name=".ctor",
        )
        (load,) = native.site(
            code=ctor,
            pattern=(f"mov rax,[rsi+{setter:#x}]",),
        )
        body = {i.ip: i for i in ctor}
        store = body[load.next_ip]
        if store.code != Code.MOV_RM64_IMM32 or not _operand(
            i=store,
            base=Register.RAX,
            offset=motion,
        ):
            raise ValueError(f"{owner} 构造函数未直接写入 _SetMotionID._MotionSetID")
        # The enhanced slash keeps true in nonvolatile BL over a call.
        if owner == _ENHANCED:
            (value,) = native.site(
                code=ctor,
                pattern=("mov bl,1",),
            )
            (write,) = native.site(
                code=ctor,
                pattern=(f"mov [rsi+{enable:#x}],bl",),
            )
            if value.ip >= write.ip or any(
                _writes(
                    instruction=i,
                    register=Register.RBX,
                )
                for i in ctor
                if value.ip < i.ip < write.ip
            ):
                raise ValueError(f"{owner} 启用标记来源变化")
        else:
            _, write = native.site(
                code=ctor,
                pattern=("mov al,1", f"mov [rsi+{enable:#x}],al"),
            )
        if store.ip >= write.ip or not all(
            _this(
                body=body,
                register=Register.RSI,
                before=i.ip,
            )
            for i in (load, write)
        ):
            raise ValueError(f"{owner} 构造函数的动作或技能写入对象变化")
        proof = {"shellEnableAddress": hex(write.ip), **common}
        override = native.body(
            owner=owner,
            name="doUpdate",
            returns=_UPDATE,
        )
        transfers = [
            i
            for i in override
            if (i.is_call_near or i.is_jmp_short_or_near)
            and i.near_branch_target == update[0].ip
        ]
        if len(transfers) != 1:
            raise ValueError(f"{owner} 基类更新调用应唯一，实际有 {len(transfers)} 项")
        base = transfers[0]
        if base.is_call_near:
            proof["baseUpdateAddress"] = hex(base.ip)
        if not _this(
            body={i.ip: i for i in override},
            register=Register.RDX,
            before=base.ip,
        ):
            raise ValueError(f"{owner} 基类更新调用的对象变化")
        result[owner, store.immediate(operand=1)] = proof
    return result


def verify_motion_rules(
    *,
    code_cache: NativeCodeCache,
    vtable_bias: int,
    methods,
    records: dict,
    play_target: int,
) -> MotionProof:
    native = _Native(
        code_cache=code_cache,
        records=records,
    )
    _sequence_selection(native=native)
    _attack_group(native=native)
    add, manager = _filter_manager(native=native)
    mantle = _mantle(
        native=native,
        add=add,
        manager=manager,
    )
    update = native.body(
        owner=_CHARGE,
        name="doUpdate",
        returns=_UPDATE,
    )
    level = native.field(
        owner=_HANDLING,
        name="_ChargeLevel",
        expected=_LEVEL,
    )
    charge, enhanced = _charge_filters(
        native=native,
        update=update,
        level=level,
        add=add,
        manager=manager,
    )
    return MotionProof(
        mantle=mantle,
        charge=charge,
        enhanced=enhanced,
        dark_wave=_dark_wave(
            native=native,
            update=update,
            level=level,
        ),
        branches=branch_addresses(
            image=code_cache.image,
            vtable_bias=vtable_bias,
            methods=methods,
            records=records,
            play_target=play_target,
        ),
    )
