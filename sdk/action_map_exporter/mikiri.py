"""Recover the _IsRed branch of Wp03's Mikiri Slash from doEnter."""

from collections import defaultdict
from dataclasses import replace
import json

from iced_x86 import Code, Decoder, FlowControl, MemorySizeExt, Register, RegisterExt

from .action_data import ActionDataCatalog, _ACTION_ENUM
from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionGuide, ActionSeed, MotionSetHit
from .motion_fields import _WRITES
from .scanners import MotionSetScanner, _function_length, _INSTRUCTION_INFO
from .shared.native_validation import _method

_ACTION = "app.Wp03Action.cMikiriSlash"
_BASE = "app.cWpAttackActionBase"
_SUPPORTER = "ace.cCharacterMotionSupporter"
MIKIRI_TYPES = {_ACTION, _BASE, _SUPPORTER}
_GUIDE_PATH = "STM/GameDesign/Common/Player/ActionGuide/ActionGuideData_Wp03RedAuraChangeName.user.3.json"


def _unique(items, label, owner=_ACTION):
    values = list(items)
    if len(values) != 1:
        raise ValueError(f"{owner}: {label} 匹配到 {len(values)} 项，预期唯一")
    return values[0]


def _red_guide(catalog: ActionDataCatalog, action: ActionSeed) -> ActionGuide:
    path = catalog.natives_directory / _GUIDE_PATH
    kind = "app.user_data.ActionGuideData_Wp03RedAuraChangeName"
    rows = json.loads(s=path.read_text(encoding="utf-8"))

    def guide_id(value):
        match = _ACTION_ENUM.fullmatch(string=value)
        if not match:
            raise ValueError(f"{path}: 无效的动作枚举 {value!r}")
        return int(match[1])

    entries = (row[kind + ".cData"] for root in rows for row in root[kind]["_Values"])
    red_id = _unique(
        items=(
            guide_id(value=row["_RedAuraAction"])
            for row in entries
            if guide_id(value=row["_TransitionAction"]) == action.guide_id
        ),
        label=f"{path} _TransitionAction={action.guide_id}",
        owner=action.class_name,
    )
    return _unique(
        items=(
            g
            for g in catalog.guides
            if g.scope == action.scope
            and g.guide_id == red_id
            and g.name_guid
            and g.japanese_name
            and red_id != action.guide_id
        ),
        label=f"_RedAuraAction={red_id} ActionGuide 名称",
        owner=action.class_name,
    )


def _trace(scanner: MotionSetScanner, records: dict):
    def method(owner, name, parameters, returns):
        return _method(
            records=records,
            identity=dict(
                type=owner,
                method=name,
                parameters=parameters,
                parameterModifiers=[None] * len(parameters),
                returns=returns,
                implFlags="HasThis",
            ),
        )

    def offset(owner, name, expected):
        field = records[owner]["fields"][name]
        if field["type"] != expected or "Static" in field["flags"]:
            raise ValueError(f"{owner}.{name} 应为 {expected} 实例字段")
        return int(field["offset_from_base"], 16)

    entry = method(
        owner=_ACTION,
        name="doEnter",
        parameters=[],
        returns="ace.ActionDef.ENTER_RESULT",
    )
    setter = method(
        owner=_SUPPORTER,
        name="setMotion",
        parameters=["System.UInt32", "System.Int32"],
        returns="System.Void",
    )
    red = offset(
        owner=_ACTION,
        name="_IsRed",
        expected="System.Boolean",
    )
    motion = offset(
        owner=_BASE,
        name="_Motion",
        expected="System.UInt32",
    )
    data = scanner.image.read_function_bytes(
        virtual_address=entry,
        requested_length=_function_length(
            addresses=scanner.function_addresses,
            address=entry,
            maximum=scanner.max_function_bytes,
        ),
    )
    code = list(
        Decoder(
            bitness=64,
            data=data,
            ip=entry,
        )
    )
    call = _unique(
        items=(
            i
            for i in code
            if i.code == Code.CALL_REL32_64 and i.near_branch_target == setter
        ),
        label="doEnter → setMotion",
    )
    code = [i for i in code if i.ip < call.ip]

    # RDX carries this. Only accept the reviewed nonvolatile copy, unchanged
    # through the final call, and direct field operands on that same object.
    writes = defaultdict(list)
    for i in code:
        for reg in _INSTRUCTION_INFO.info(instruction=i).used_registers():
            if reg.access in _WRITES:
                writes[RegisterExt.full_register(register=reg.register)].append(i)
    this = _unique(
        items=writes[Register.RDI],
        label="this → rdi",
    )
    if (
        this.code != Code.MOV_RM64_R64
        or this.op0_register != Register.RDI
        or this.op1_register != Register.RDX
        or any(i.ip < this.ip for i in writes[Register.RDX])
        or any(i.flow_control != FlowControl.NEXT for i in code if i.ip < this.ip)
    ):
        raise ValueError(f"{_ACTION}: 无法确认 rdi 为 this")
    fields = [
        i
        for i in code
        if i.memory_base == Register.RDI and i.memory_index == Register.NONE
    ]
    load = _unique(
        items=(
            i
            for i in fields
            if i.code == Code.MOVZX_R32_RM8
            and i.memory_displacement == red
            and i.op0_register == Register.EAX
        ),
        label="_IsRed → eax",
    )
    # A wider access starting in the preceding field can also overwrite _Motion.
    accesses = [
        i
        for i in fields
        if i.memory_displacement < motion + 4
        and i.memory_displacement + MemorySizeExt.size(memory_size=i.memory_size)
        > motion
    ]
    if len(accesses) != 2:
        raise ValueError(f"{_ACTION}: 无法唯一定位 _Motion 写入与读回")
    store, read = accesses
    if not (
        this.ip < load.ip < store.ip < read.ip
        and store.memory_displacement == read.memory_displacement == motion
        and store.code == Code.MOV_RM32_R32
        and store.op1_register == Register.EAX
        and read.code == Code.MOV_R32_RM32
        and read.op0_register == Register.R8D
        and writes[Register.R8][-1] == read
    ):
        raise ValueError(f"{_ACTION}: _Motion 未从 eax 写入并读回 r8d")

    # Branches between store and reload are local to that interval. Neither
    # the calculation nor the argument setup may be entered halfway.
    for i in code:
        if i.flow_control in (
            FlowControl.CONDITIONAL_BRANCH,
            FlowControl.UNCONDITIONAL_BRANCH,
        ):
            if not (
                i.ip < load.ip
                and entry <= i.near_branch_target <= load.ip
                or store.ip < i.ip < read.ip
                and store.ip < i.near_branch_target <= read.ip
            ):
                raise ValueError(f"{_ACTION}: _Motion 控制流变化 {i.ip:#x}")
        elif i.flow_control != FlowControl.NEXT and not (
            i.flow_control in (FlowControl.CALL, FlowControl.INDIRECT_CALL)
            and (i.ip < load.ip or store.ip < i.ip < read.ip)
        ):
            raise ValueError(f"{_ACTION}: 意外的控制转移 {i.ip:#x}")
    ops = [i for i in writes[Register.RAX] if load.ip < i.ip < store.ip]
    if (
        len(ops) != 2
        or ops[0].code != Code.SHL_RM32_IMM8
        or ops[0].op0_register != Register.EAX
        or ops[1].code != Code.ADD_EAX_IMM32
    ):
        raise ValueError(f"{_ACTION}: 未定位 _IsRed 移位加基数计算")
    shift, add = ops
    amount = shift.immediate8 & 31
    return (
        add,
        (add.immediate32 + (1 << amount)) & 0xFFFFFFFF,
        (
            ("condition", "_IsRed=true"),
            ("flagOffset", red),
            ("flagLoad", hex(load.ip)),
            ("shiftAddress", hex(shift.ip)),
            ("shift", amount),
            ("baseMotionSetId", add.immediate32),
            ("field", _BASE + "._Motion"),
            ("fieldOffset", motion),
            ("storeAddress", hex(store.ip)),
            ("reloadAddress", hex(read.ip)),
            ("setMotionCall", hex(call.ip)),
            ("setMotionTarget", hex(setter)),
        ),
    )


def add_mikiri_branch(
    catalog: ActionDataCatalog,
    scanner: MotionSetScanner,
    records: dict,
    methods: Il2CppMethodCatalog,
    hits_by_action: dict[ActionSeed, list[MotionSetHit]],
) -> None:
    action = _unique(
        items=(a for a in catalog.actions if a.class_name == _ACTION),
        label="ActionParam",
    )
    if _BASE not in methods.lineage(type_name=_ACTION):
        raise ValueError(f"{_ACTION}: 缺少基类 {_BASE}")
    guide = _red_guide(
        catalog=catalog,
        action=action,
    )
    add, motion_set, evidence = _trace(
        scanner=scanner,
        records=records,
    )
    hits = hits_by_action[action]
    base = _unique(
        items=(
            h
            for h in hits
            if h.instruction_address == add.ip
            and h.target.motion_set_id == add.immediate32
        ),
        label="普通 MotionSet",
    )
    target = scanner.targets.find(
        scope=action.scope,
        motion_set_id=motion_set,
    )
    if target is None or not target.events:
        raise ValueError(
            f"{_ACTION}: _IsRed=true 的 MotionSet {motion_set:#x} 缺少攻击轨道"
        )
    hits.append(
        replace(
            base,
            target=target,
            variant_guide=guide,
            variant_evidence=(
                *evidence,
                ("sourcePath", _GUIDE_PATH),
                ("transitionAction", action.guide_id),
                ("redAuraAction", guide.guide_id),
            ),
        )
    )
