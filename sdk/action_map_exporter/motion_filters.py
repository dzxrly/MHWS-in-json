"""Prove Wp03's unconditional motion filter writes before excluding events."""

from dataclasses import replace
import struct

from .il2cpp_methods import Il2CppMethodCatalog, _method_base_name
from .models import ActionSeed, MotionSetHit
from .scanners import MotionSetScanner, _function_length
from .shared.native_validation import _method, _shape

_FIELDS = "app.Wp03_MotSeqFilter"
_ID = "app.MOTION_SEQUENCE_FILTER_ID"
_MANAGER = "app.cMotionSequenceFilterManager"
_ACTIONS = {
    "app.Wp03Action.cSlash1": "Slash1",
    "app.Wp03Action.cWpMoveOn": "Slash1",
    "app.Wp03Action.cWpStepOn": "Slash1",
    "app.Wp03Action.cSlash2": "Slash2",
}
FILTER_TYPES = {_FIELDS, _ID, _MANAGER, *_ACTIONS}

# _shape masks only relocated RIP operands and outgoing branch targets.
# .cctor copies two adjacent 32-byte blocks, then writes two trailing IDs.
_INITIALIZER = (
    "c5fc280500000000c5fc290500000000"
    "c5fc280500000000c5fc290500000000"
    "48b8010000000100000048890500000000"
    "48b8010000000200000048890500000000c5f877c3"
)
# Entire straight-line prefix from doUpdate entry through the first call.
_UPDATE = (
    "5657534883ec404889d74889ce488b05000000004831e04889442438"
    "488b4258"  # mov rax,[rdx+58h]
    "488b0d00000000"  # mov rcx,[rip+filter]
    "488b9010020000"  # mov rdx,[rax+210h]
    "4c8d442430498908"  # lea r8,[rsp+30h]; mov [r8],rcx
    "c744242000000000"  # mov dword ptr [rsp+20h],0
    "4889f14531c9"  # mov rcx,rsi; xor r9d,r9d
    "e800000000"  # call addMotionSequenceFilter
)


def _trace(
    scanner: MotionSetScanner, records: dict, owner: str, method: str, expected: str
):
    address = _method(
        records=records,
        identity=dict(
            type=owner,
            method=method,
            parameters=[],
            parameterModifiers=[],
            returns=(
                "System.Void" if method == ".cctor" else "ace.ActionDef.UPDATE_RESULT"
            ),
            implFlags="" if method == ".cctor" else "HasThis",
        ),
    )
    shape, calls, rip = _shape(
        image=scanner.image,
        address=address,
        length=_function_length(
            addresses=scanner.function_addresses,
            address=address,
            maximum=min(
                scanner.max_function_bytes,
                len(expected) // 2,
            ),
        ),
    )
    if shape != expected:
        raise ValueError(f"{owner}.{method}: 动作过滤标识初始化或调用指令变化")
    return address, calls, rip


def apply_wp03_filters(
    scanner: MotionSetScanner,
    records: dict,
    methods: Il2CppMethodCatalog,
    hits_by_action: dict[ActionSeed, list[MotionSetHit]],
) -> None:
    actions = [
        a for a, hits in hits_by_action.items() if hits and a.class_name in _ACTIONS
    ]
    if not actions:
        return
    setter = _method(
        records=records,
        identity=dict(
            type=_MANAGER,
            method="addMotionSequenceFilter",
            parameters=[_ID, "System.Boolean", "System.Int32"],
            parameterModifiers=[None] * 3,
            returns="System.Void",
            implFlags="HasThis",
        ),
    )
    _, _, blocks = _trace(
        scanner=scanner,
        records=records,
        owner=_FIELDS,
        method=".cctor",
        expected=_INITIALIZER,
    )
    _, base, source, destination, tail1, tail2 = blocks.values()
    if (destination, tail1, tail2) != (base + 32, base + 64, base + 72):
        raise ValueError(f"{_FIELDS}: 静态字段块布局变化")
    for name, offset in (("PageNo", 0), ("FilterNo", 4)):
        field = records[_ID]["fields"][name]
        if (
            field["type"] != "System.UInt32"
            or "Static" in field["flags"]
            or int(
                field["offset_from_fieldptr"],
                base=16,
            )
            != offset
        ):
            raise ValueError(f"{_ID}.{name}: 过滤标识布局变化")

    for action in actions:
        owner = action.class_name
        name = _ACTIONS[owner]
        field = records[_FIELDS]["fields"][name]
        offset = int(
            field["offset_from_fieldptr"],
            base=16,
        )
        if (
            field["type"] != _ID
            or "Static" not in field["flags"]
            or "InitOnly" not in field["flags"]
            or offset not in (32, 40)
        ):
            raise ValueError(f"{_FIELDS}.{name}: 过滤字段布局变化")
        entry, calls, rip = _trace(
            scanner=scanner,
            records=records,
            owner=owner,
            method="doUpdate",
            expected=_UPDATE,
        )
        _, (load_offset, loaded) = rip.items()
        ((call_offset, target),) = calls.items()
        if target != setter or loaded != base + offset:
            raise ValueError(
                f"{owner}.doUpdate: 未确认 addMotionSequenceFilter({_FIELDS}.{name})"
            )
        value = scanner.image.read_function_bytes(
            virtual_address=source + loaded - destination,
            requested_length=8,
        )
        if (
            value
            != scanner.image.read_function_bytes(
                virtual_address=loaded,
                requested_length=8,
            )
            or len(value) != 8
        ):
            raise ValueError(f"{_FIELDS}.{name}: 静态字段与初始化值不一致")
        page, bit = struct.unpack(
            "<II",
            value,
        )
        if page != 0 or bit >= 32:
            raise ValueError(f"{_FIELDS}.{name}: 未核实的过滤页或位 {page}.{bit}")
        evidence = (
            ("field", f"{_FIELDS}.{name}"),
            ("page", page),
            ("bit", bit),
            ("callerType", owner),
            ("callerMethod", "doUpdate"),
            ("callerFunctionAddress", hex(entry)),
            ("loadInstructionAddress", hex(entry + load_offset)),
            ("callInstructionAddress", hex(entry + call_offset)),
            ("callTarget", hex(setter)),
        )
        filtered = []
        for hit in hits_by_action[action]:
            # Every nonempty exclusion page needs a match. Only page 0 has
            # a proven active bit, so pages 1 and 2 must both be known empty.
            events = []
            for event in hit.target.events:
                data = dict(event.track_data)
                if (
                    data.get("invalidFilter1") == 0
                    and data.get("invalidFilter2") == 0
                    and "invalidFilter0" in data
                    and data["invalidFilter0"] & (1 << bit)
                ):
                    continue
                events.append(event)
            filtered.append(
                replace(
                    hit,
                    target=replace(
                        hit.target,
                        events=tuple(events),
                    ),
                    active_filter=evidence,
                )
            )
        hits_by_action[action] = filtered

    # cSlash1NoCombo overrides judgeSlashDir only. Its inherited doEnter
    # and setSlashMot must use the same red branch and doUpdate filter.
    parent = "app.Wp03Action.cSlash1"
    for child, hits in hits_by_action.items():
        if child.class_name != "app.Wp03Action.cSlash1NoCombo":
            continue
        inherited = {
            _method_base_name(method_name=method.method_name)
            for method in methods.inherited_methods(
                type_name=child.class_name,
                namespace_prefix="app.Wp03Action.",
            )
            if method.type_name == parent
        }
        owners = [
            action
            for action in actions
            if action.class_name == parent
            and action.scope == child.scope
            and action.guide_id == child.guide_id
        ]
        if len(owners) != 1 or not {"doEnter", "doUpdate", "setSlashMot"} <= inherited:
            raise ValueError(f"{child.class_name}: 直斩的继承方法或动作指南发生变化")
        hits_by_action[child] = [
            *(hit for hit in hits if hit.action_class != parent),
            *(
                hit
                for hit in hits_by_action[owners[0]]
                if hit.action_class == parent
                and _method_base_name(method_name=hit.method_name) in inherited
            ),
        ]
