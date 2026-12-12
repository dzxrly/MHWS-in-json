"""Recover Wp03's four direction-indexed MotionSets from the doEnter table."""

from struct import Struct

from iced_x86 import Code

from .crimson import _offset
from .il2cpp_methods import Il2CppMethodCatalog, _method_base_name
from .mikiri import _SUPPORTER, _unique
from .models import ActionSeed, MotionSetHit
from .scanners import MotionSetScanner, _code_name, _function_length
from .shared.native_validation import _method, _shape

_ACTION = "app.Wp03Action.cWeakHitSlashDir"
_DIRECTION = "ace.AceUtil.DIR4_FBLR"
DIRECTION_TYPES = {_ACTION, _DIRECTION, _SUPPORTER}
_TABLE = Struct("<4I")

# Entire doEnter through ret. _shape masks RIP displacements and external
# calls, preserving the local jumps, field operands and argument setup.
_ENTER = (
    "5657534883ec204889d64889cf488b4258488b9088030000488b02488b40e0ff10"
    "488b4028488b802001000080782000742d"
    "488b4658488b9088030000488b02488b40e04889f9ff10488b4028488b802001000080782000740d8b5824eb27"
    # Read this->_SlashDir or store the new EBX value before the unsigned guard.
    "8b9ef8000000eb25488b150000000031db4889f94531c0e8000000004889f94889c2e800000000"
    "899ef800000083fb0377244863c3488d0d00000000"
    # mov r8d,[rcx+rax*4] through setMotion, then the out-of-range join.
    "448b0481488b4658488b90300400004889f94531c9e800000000"
    "c686fc0000000031c04883c4205b5f5ec3"
)


def add_slash_directions(
    *,
    scanner: MotionSetScanner,
    records: dict,
    methods: Il2CppMethodCatalog,
    hits_by_action: dict[ActionSeed, list[MotionSetHit]],
) -> None:
    action = _unique(
        items=(a for a in hits_by_action if a.class_name == _ACTION),
        owner=_ACTION,
        label="ActionParam",
    )
    entry = _method(
        records=records,
        identity=dict(
            type=_ACTION,
            method="doEnter",
            parameters=[],
            parameterModifiers=[],
            returns="ace.ActionDef.ENTER_RESULT",
            implFlags="HasThis",
        ),
    )
    method = _unique(
        items=(
            m
            for m in methods.target_methods[_ACTION]
            if m.function_address == entry
            and _method_base_name(method_name=m.method_name) == "doEnter"
        ),
        owner=_ACTION,
        label="doEnter 方法索引",
    )
    setter = _method(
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
    offset = _offset(
        records=records,
        owner=_ACTION,
        name="_SlashDir",
        expected=_DIRECTION,
    )
    fields = records[_DIRECTION]["fields"]
    values = {
        name: field["default"]
        for name, field in fields.items()
        if field["type"] == _DIRECTION and "Literal" in field["flags"]
    }
    if fields["value__"]["type"] != "System.Int32" or values != dict(
        F=0,
        B=1,
        L=2,
        R=3,
        MAX=4,
        NONE=0xFFFFFFFF,
    ):
        raise ValueError(f"{_ACTION}: {_DIRECTION} 枚举变化")

    shape, calls, rip = _shape(
        image=scanner.image,
        address=entry,
        length=_function_length(
            addresses=scanner.function_addresses,
            address=entry,
            maximum=len(_ENTER) // 2,
        ),
    )
    if offset != 0xF8 or shape != _ENTER or calls.get(0xB0) != setter:
        raise ValueError(f"{_ACTION}: _SlashDir 读写、方向选表或 setMotion 调用变化")
    table = rip[0x94]
    data = scanner.image.read_function_bytes(
        virtual_address=table,
        requested_length=_TABLE.size,
    )
    if len(data) != _TABLE.size:
        raise ValueError(f"{_ACTION}: 方向表 {table:#x} 不完整")
    motions = _TABLE.unpack(data)
    if len(set(motions)) != len(motions):
        raise ValueError(f"{_ACTION}: 方向表 {table:#x} 出现重复 MotionSet")

    hits = []
    for direction in "FBLR":
        index = values[direction]
        motion = motions[index]
        target = scanner.targets.find(
            scope=action.scope,
            motion_set_id=motion,
        )
        if target is None or not target.events:
            raise ValueError(
                f"{_ACTION}: {direction} 的 MotionSet {motion:#x} 缺少攻击轨道"
            )
        hits.append(
            MotionSetHit(
                action_class=_ACTION,
                method_name=method.method_name,
                function_address=entry,
                instruction_address=entry + 0x9B,
                instruction_code=_code_name(code=Code.MOV_R32_RM32),
                immediate_operand=-1,  # Indexed memory load, no immediate operand.
                target=target,
                variant_evidence=(
                    ("condition", f"_SlashDir={direction}"),
                    ("direction", direction),
                    ("directionValue", index),
                    ("field", _ACTION + "._SlashDir"),
                    ("fieldType", _DIRECTION),
                    ("fieldOffset", offset),
                    ("fieldLoad", hex(entry + 0x5F)),
                    ("fieldStore", hex(entry + 0x86)),
                    ("rangeCheck", hex(entry + 0x8C)),
                    ("tableReference", hex(entry + 0x94)),
                    ("tableAddress", hex(table)),
                    ("loadAddress", hex(entry + 0x9B)),
                    ("setMotionCall", hex(entry + 0xB0)),
                    ("setMotionTarget", hex(setter)),
                ),
            )
        )
    hits_by_action[action].extend(hits)
