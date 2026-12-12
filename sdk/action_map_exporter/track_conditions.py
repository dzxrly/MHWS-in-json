"""Label conditions shared by all attack track events of a motion relation."""

from struct import Struct
from typing import Any

from iced_x86 import Code, Decoder, Register

from .pe import PeImage
from .shared.native_validation import _method

_FILTER_ID = "app.MOTION_SEQUENCE_FILTER_ID"
_WP00_FILTER = "app.Wp00_MotSeqFilter"
_COMMON_FILTER = "app.WpCommon_MotSeqFilter"
FILTER_TYPES = {_FILTER_ID, _WP00_FILTER, _COMMON_FILTER}

_CHARGE_LEVELS = {1: (0,), 2: (1,), 4: (2,), 8: (3,), 3: (0, 1)}
_ENHANCED_CHARGE_LEVEL = {14: 0, 13: 1, 11: 2, 7: 3}
_EXCLUDED_CHARGE_LEVELS = {1: (0,), 7: (0, 1, 2)}
_ENHANCED_BIT = 9
_MANTLE_BIT = 21
_WEAPON_SCOPES = {f"Wp{index:02d}" for index in range(14)}
_MOTION_SOURCE = "static_action_motion"
_MOTION_SOURCES = {_MOTION_SOURCE, "static_action_name_hash"}
_MASK_FIELDS = (
    "filter0",
    "filter1",
    "filter2",
    "invalidFilter0",
    "invalidFilter1",
    "invalidFilter2",
)


def _field_offset(*, records, owner, name, field_type, static):
    field = records.get(owner, {}).get("fields", {}).get(name, {})
    flags = field.get("flags", "")
    if (
        field.get("type") != field_type
        or ("Static" in flags) != static
        or (static and "InitOnly" not in flags)
    ):
        raise ValueError(f"{owner}.{name}: 动作过滤字段类型或标记变化")
    return int(
        field["offset_from_fieldptr"],
        base=16,
    )


def _copied_filter_ids(*, image, records, owner):
    address = _method(
        records=records,
        identity={
            "type": owner,
            "method": ".cctor",
            "parameters": [],
            "parameterModifiers": [],
            "returns": "System.Void",
            "implFlags": "",
        },
    )
    decoder = Decoder(
        bitness=64,
        data=image.read_function_bytes(
            virtual_address=address,
            requested_length=96,
        ),
        ip=address,
    )
    blocks = bytearray()
    base = None
    load = decoder.decode()
    while load.code == Code.VEX_VMOVAPS_YMM_YMMM256:
        store = decoder.decode()
        if (
            not load.is_ip_rel_memory_operand
            or load.op0_register != Register.YMM0
            or store.code != Code.VEX_VMOVAPS_YMMM256_YMM
            or not store.is_ip_rel_memory_operand
            or store.op1_register != Register.YMM0
        ):
            raise ValueError(f"{owner} .cctor: 动作过滤初始化指令变化")
        destination = store.ip_rel_memory_address
        if base is None:
            base = destination
        block = image.read_function_bytes(
            virtual_address=load.ip_rel_memory_address,
            requested_length=32,
        )
        if destination != base + len(blocks) or len(block) != 32:
            raise ValueError(f"{owner} .cctor: 动作过滤初始化块布局变化")
        blocks.extend(block)
        load = decoder.decode()

    # The common initializer writes one trailing ID after the vector copy.
    if owner == _COMMON_FILTER and base is not None:
        store = decoder.decode()
        if (
            load.code != Code.MOV_R64_IMM64
            or load.op0_register != Register.RAX
            or store.code != Code.MOV_RM64_R64
            or store.op1_register != Register.RAX
            or not store.is_ip_rel_memory_operand
            or store.ip_rel_memory_address != base + len(blocks)
        ):
            raise ValueError(f"{owner} .cctor: 动作过滤初始化末尾写入变化")
        load = decoder.decode()
    if (
        not blocks
        or load.code != Code.VEX_VZEROUPPER
        or decoder.decode().code != Code.RETNQ
    ):
        raise ValueError(f"{owner} .cctor: 动作过滤初始化结尾变化")
    return blocks


def verify_track_filters(*, image: PeImage, records: dict[str, dict[str, Any]]) -> None:
    """Check the copied (page, bit index) values of the fields used below."""
    for name, expected in (("PageNo", 0), ("FilterNo", 4)):
        offset = _field_offset(
            records=records,
            owner=_FILTER_ID,
            name=name,
            field_type="System.UInt32",
            static=False,
        )
        if offset != expected:
            raise ValueError(f"{_FILTER_ID}.{name}: 动作过滤标识布局变化")

    # cChargeAttackBase.doUpdate selects the charge filter via getMotSeqFilterID_ChageLv.
    # cHunterWeaponHandlingBase.update sets Active_ASkill005 after isWearActiveMantle(4).
    layout = Struct("<II")
    for owner, fields in (
        (
            _WP00_FILTER,
            {
                **{f"ChargeLv{level}": level for level in range(4)},
                "SpiritSlashEnhanced": _ENHANCED_BIT,
            },
        ),
        (_COMMON_FILTER, {"Active_ASkill005": _MANTLE_BIT}),
    ):
        blocks = _copied_filter_ids(
            image=image,
            records=records,
            owner=owner,
        )
        for name, bit in fields.items():
            offset = _field_offset(
                records=records,
                owner=owner,
                name=name,
                field_type=_FILTER_ID,
                static=True,
            )
            if (
                offset < 0
                or offset % layout.size
                or offset + layout.size > len(blocks)
                or layout.unpack_from(
                    blocks,
                    offset=offset,
                )
                != (0, bit)
            ):
                raise ValueError(f"{owner}.{name}: 动作过滤标识不是第 0 页第 {bit} 位")


def _unanimous_masks(*, evidence):
    unanimous = None
    if not isinstance(evidence, list):
        return None
    for item in evidence:
        events = item.get("trackEvents") if isinstance(item, dict) else None
        if not isinstance(events, list) or not events:
            return None
        for event in events:
            if not isinstance(event, dict):
                return None
            masks = tuple(event.get(field) for field in _MASK_FIELDS)
            if any(type(mask) is not int for mask in masks):
                return None
            if unanimous is not None and masks != unanimous:
                return None
            unanimous = masks
    return unanimous


def _track_condition(*, scope, enabled, excluded):
    condition = {"kind": "motion_track"}
    if enabled == 1 << _MANTLE_BIT:
        if scope not in _WEAPON_SCOPES:
            return None
        if scope == "Wp00" and excluded in _EXCLUDED_CHARGE_LEVELS:
            condition["excludedChargeLevels"] = list(_EXCLUDED_CHARGE_LEVELS[excluded])
        # The Wp03 motion scan has already applied the action's filter writes.
        elif excluded != 0 and (scope != "Wp03" or excluded not in {32, 64}):
            return None
        condition["corruptedMantleActive"] = True
        return condition

    if scope != "Wp00":
        return None
    enhanced = 1 << _ENHANCED_BIT
    if enabled in _CHARGE_LEVELS and excluded in {0, enhanced}:
        condition["chargeLevels"] = list(_CHARGE_LEVELS[enabled])
        if excluded == enhanced:
            condition["secondHitEnhanced"] = False
        return condition
    if enabled == enhanced and excluded in _ENHANCED_CHARGE_LEVEL:
        condition["chargeLevels"] = [_ENHANCED_CHARGE_LEVEL[excluded]]
        condition["secondHitEnhanced"] = True
        return condition
    return None


def add_track_conditions(*, relations: list[dict[str, Any]]) -> None:
    """Append the recognized conditions in place after relation merging."""
    for relation in relations:
        sources = set(relation["source"].split("+"))
        if (
            _MOTION_SOURCE not in sources
            or not sources <= _MOTION_SOURCES
            or relation.get("shellEvidence")
        ):
            continue
        evidence = relation.get("evidence", [])
        directions = {
            item.get("motionBranch", {}).get("direction") for item in evidence
        }
        if len(directions) == 1 and None not in directions:
            relation["conditions"].append(
                {"kind": "slash_direction", "direction": directions.pop()}
            )
        masks = _unanimous_masks(evidence=evidence)
        if masks is None:
            continue
        enabled, page1, page2, excluded, excluded_page1, excluded_page2 = masks
        if page1 or page2 or excluded_page1 or excluded_page2:
            continue
        condition = _track_condition(
            scope=relation["scope"],
            enabled=enabled,
            excluded=excluded,
        )
        if condition is not None and condition not in relation["conditions"]:
            relation["conditions"].append(condition)
