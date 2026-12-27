"""Shared PE, IL2CPP, and scoped ShellGraph helpers for native shell triggers."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
import re
from typing import Any

from iced_x86 import (
    Code,
    Decoder,
    Instruction,
    InstructionInfoFactory,
    Mnemonic,
    OpAccess,
    OpKind,
    Register,
    RegisterExt,
)

from .il2cpp_methods import Il2CppMethodCatalog
from .models import Il2CppMethod, RequestSetIdentity, ShellEntryRecord
from .pe import PeImage
from .request_sets import relative_rcol_path
from .shared.native_validation import _function_ranges
from .shell_requests import ShellRequestResolution
from .shells import ShellCatalog, enum_name

_METHOD_INDEX_SUFFIX = re.compile(r"\d+$")
_ENUM_PREFIX = re.compile(r"^\[(-?\d+)\]\s*(.*)$")
_IMMEDIATE_KINDS = frozenset(
    {
        OpKind.IMMEDIATE8,
        OpKind.IMMEDIATE8_2ND,
        OpKind.IMMEDIATE16,
        OpKind.IMMEDIATE32,
        OpKind.IMMEDIATE64,
        OpKind.IMMEDIATE8TO16,
        OpKind.IMMEDIATE8TO32,
        OpKind.IMMEDIATE8TO64,
        OpKind.IMMEDIATE32TO64,
    }
)
_WRITE_ACCESSES = frozenset(
    {
        OpAccess.WRITE,
        OpAccess.COND_WRITE,
        OpAccess.READ_WRITE,
        OpAccess.READ_COND_WRITE,
    }
)
_INFO_FACTORY = InstructionInfoFactory()
CALL_CHILD_BASE = "ace.mcShellCallChildShellBase"
CALL_TYPE = "ace.ShellDef.ShellCallType"

_CHILD_MINI_PARAM_TRIGGERS = {
    "app.cShellminiParamCallDelayChildShell": "delay",
    "app.cShellminiParamCallLifespanChildShell": "lifespan",
    "app.cShellminiParamCallEnemyHitChildShell": "enemy_hit",
    "app.cShellminiParamCallGroundHitChildShell": "ground_hit",
    "app.cShellminiParamCallWallHitChildShell": "wall_hit",
    "app.cShellminiParamCallCeilingHitChildShell": "ceiling_hit",
    "app.cShellminiParamCallTerrainHitChildShell": "terrain_hit",
    "app.cShellminiParamCallObjHitChildShell": "obj_hit",
    "app.cShellminiParamCallCustomChildShell": "custom",
}


@dataclass(frozen=True, slots=True)
class ChildShellLink:
    trigger_kind: str
    child_hash: int
    mini_param_type: str
    custom_index: int | None = None
    custom_index_name: str | None = None
    delay_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class MainParamInfo:
    path: str
    life_sec: float | None
    raw_tsugiya_atk_rates: tuple[object, ...]
    child_links: tuple[ChildShellLink, ...]

    @property
    def tsugiya_atk_rates(self) -> tuple[float, ...]:
        # Unrelated arrows carry zero-filled arrays. Only an actual detonation
        # reads these rates, and each slot selects exactly one charge level.
        rates = []
        for index, rate in enumerate(self.raw_tsugiya_atk_rates):
            if type(rate) not in (int, float) or not isfinite(rate) or rate <= 0:
                raise ValueError(
                    f"{self.path} 的 _TsugiyaAtkRate[{index}] 无效 ({rate!r})"
                )
            rates.append(float(rate))
        return tuple(rates)


@dataclass(frozen=True, slots=True)
class AttackParamLimits:
    battle_riding_attack_type: str
    is_raw_scar_limit: bool
    is_weak_point_limit: bool

    def condition_tokens(self) -> list[str]:
        tokens: list[str] = []
        if self.battle_riding_attack_type == "FINISH":
            tokens.append("battle_riding_finish")
        if self.is_raw_scar_limit and self.is_weak_point_limit:
            tokens.append("raw_scar_and_weak_point_limits")
        elif self.is_raw_scar_limit:
            tokens.append("raw_scar_only")
        elif self.is_weak_point_limit:
            tokens.append("weak_point_only")
        return tokens


def method_stem(name: str) -> str:
    return _METHOD_INDEX_SUFFIX.sub("", name)


def parse_enum_pair(value: object) -> tuple[int | None, str]:
    if not isinstance(value, str):
        return None, ""
    match = _ENUM_PREFIX.match(value.strip())
    if not match:
        return None, value.strip()
    return int(match.group(1)), match.group(2).strip()


def pe_rva(image: PeImage, address: int) -> int:
    return address - image.image_base if address >= image.image_base else address


def read_rdata_bytes(image: PeImage, address: int, size: int) -> bytes:
    # Switch tables must fit completely within the file-backed .rdata section.
    rva = pe_rva(
        image=image,
        address=address,
    )
    if not any(
        section.name == ".rdata"
        and section.virtual_address <= rva
        and rva + size
        <= section.virtual_address + min(section.virtual_span, section.raw_size)
        for section in image._sections
    ):
        return b""
    return image.read_function_bytes(
        virtual_address=address,
        requested_length=size,
    )


class NativeCodeCache:
    """Bounded, unwind-aware decoder cache shared across trigger scanners."""

    def __init__(
        self,
        *,
        image: PeImage,
        function_addresses: list[int],
    ) -> None:
        self.image = image
        self.function_addresses = function_addresses
        self.unwind_ranges = _function_ranges(image=image)
        self._unwind_starts = [start for start, _ in self.unwind_ranges]
        self._decoded: dict[tuple[int, int], list[Instruction]] = {}

    def function_end(self, address: int, max_bytes: int = 16384) -> int:
        # The shared unwind index uses virtual addresses.
        pc = (
            address
            if address >= self.image.image_base
            else self.image.image_base + address
        )
        end = address + max_bytes
        following_range = bisect_right(self._unwind_starts, pc)
        if following_range and pc < self.unwind_ranges[following_range - 1][1]:
            end = min(end, address + (self.unwind_ranges[following_range - 1][1] - pc))
        elif following_range < len(self._unwind_starts):
            end = min(end, address + (self._unwind_starts[following_range] - pc))
        following = bisect_right(self.function_addresses, address)
        if following < len(self.function_addresses):
            end = min(end, self.function_addresses[following])
        return max(end, address)

    def decode(self, address: int, max_bytes: int = 16384) -> list[Instruction]:
        key = (address, max_bytes)
        cached = self._decoded.get(key)
        if cached is not None:
            return cached
        end = self.function_end(
            address=address,
            max_bytes=max_bytes,
        )
        size = end - address
        if size <= 0:
            self._decoded[key] = []
            return []
        raw = self.image.read_function_bytes(
            virtual_address=address,
            requested_length=size,
        )
        if not raw:
            self._decoded[key] = []
            return []
        insns: list[Instruction] = []
        for insn in Decoder(64, raw, ip=address):
            if insn.code == Code.INVALID:
                break
            insns.append(insn)
        self._decoded[key] = insns
        return insns


def full_reg(reg: int) -> int:
    if reg == Register.NONE:
        return Register.NONE
    return RegisterExt.full_register(register=reg)


def written_full_regs(insn: Instruction) -> set[int]:
    info = _INFO_FACTORY.info(instruction=insn)
    return {
        full_reg(reg=used.register)
        for used in info.used_registers()
        if used.access in _WRITE_ACCESSES and used.register != Register.NONE
    }


def immediate_operand(insn: Instruction, operand: int) -> int | None:
    if operand >= insn.op_count:
        return None
    if insn.op_kind(operand) not in _IMMEDIATE_KINDS:
        return None
    return insn.immediate(operand)


def find_field_offset(
    records: dict[str, dict[str, Any]],
    type_name: str,
    field_name: str,
    *,
    expected_type: str | None = None,
    required: bool = True,
) -> int | None:
    type_record = records.get(type_name)
    if not isinstance(type_record, dict):
        if required:
            raise ValueError(f"IL2CPP 元数据缺少类型 {type_name}")
        return None
    field = (type_record.get("fields") or {}).get(field_name)
    if not isinstance(field, dict) or "Static" in str(field.get("flags", "")):
        if required:
            raise ValueError(f"IL2CPP 实例字段缺失: {type_name}.{field_name}")
        return None
    if expected_type is not None and field.get("type") != expected_type:
        if required:
            raise ValueError(
                f"IL2CPP 实例字段类型变化: {type_name}.{field_name} "
                f"(expected={expected_type}, actual={field.get('type')})"
            )
        return None
    raw_offset = field.get("offset_from_base")
    if not isinstance(raw_offset, str) or not raw_offset.strip():
        if required:
            raise ValueError(f"IL2CPP 实例字段缺少偏移: {type_name}.{field_name}")
        return None
    return int(raw_offset, 16)


def find_field_offset_in_lineage(
    records: dict[str, dict[str, Any]],
    methods: Il2CppMethodCatalog,
    type_name: str,
    field_name: str,
    *,
    expected_type: str | None = None,
) -> int | None:
    for owner in methods.lineage(type_name=type_name):
        offset = find_field_offset(
            records=records,
            type_name=owner,
            field_name=field_name,
            expected_type=expected_type,
            required=False,
        )
        if offset is not None:
            return offset
    return None


def find_enum_values(
    records: dict[str, dict[str, Any]],
    enum_type: str,
    *,
    required: bool = True,
) -> dict[str, int]:
    type_record = records.get(enum_type)
    if not isinstance(type_record, dict):
        if required:
            raise ValueError(f"IL2CPP 元数据缺少枚举类型 {enum_type}")
        return {}
    values: dict[str, int] = {}
    for name, field in (type_record.get("fields") or {}).items():
        if not isinstance(field, dict):
            continue
        if "Literal" not in str(field.get("flags", "")):
            continue
        default = field.get("default")
        if isinstance(default, int) and not isinstance(default, bool):
            values[name] = default
    if required and not values:
        raise ValueError(f"IL2CPP 枚举 {enum_type} 没有常量成员")
    return values


def find_enum_names(
    records: dict[str, dict[str, Any]],
    enum_type: str,
    *,
    required: bool = True,
) -> dict[int, str]:
    values = find_enum_values(
        records=records,
        enum_type=enum_type,
        required=required,
    )
    names: dict[int, str] = {}
    for name, value in values.items():
        names.setdefault(value, name)
    return names


def find_method_vas(
    records: dict[str, dict[str, Any]],
    type_name: str,
    method_name: str,
    *,
    params: list[str] | None = None,
    returns: str | None = None,
    impl_flags: str | None = None,
) -> list[tuple[str, int]]:
    type_record = records.get(type_name)
    if not isinstance(type_record, dict):
        return []
    matches: list[tuple[str, int]] = []
    for full_name, detail in (type_record.get("methods") or {}).items():
        if not isinstance(detail, dict):
            continue
        if method_stem(name=full_name) != method_name:
            continue
        if params is not None:
            actual_params = [p.get("type") for p in detail.get("params", [])]
            if actual_params != params:
                continue
        if returns is not None and detail.get("returns", {}).get("type") != returns:
            continue
        if impl_flags is not None and detail.get("impl_flags", "") != impl_flags:
            continue
        raw_fn = detail.get("function")
        if not isinstance(raw_fn, str) or not raw_fn.strip():
            continue
        addr = int(raw_fn, 16)
        if addr:
            matches.append((full_name, addr))
    matches.sort(key=lambda item: (item[1], item[0]))
    return matches


def find_method_va(
    records: dict[str, dict[str, Any]],
    type_name: str,
    method_name: str,
    *,
    params: list[str] | None = None,
    returns: str | None = None,
    impl_flags: str | None = "HasThis",
    required: bool = True,
) -> int | None:
    matches = find_method_vas(
        records=records,
        type_name=type_name,
        method_name=method_name,
        params=params,
        returns=returns,
        impl_flags=impl_flags,
    )
    if len(matches) == 1:
        return matches[0][1]
    if not matches and not required:
        return None
    raise ValueError(
        f"原生方法无法唯一定位: {type_name}.{method_name} "
        f"(params={params}, returns={returns}, matches={len(matches)})"
    )


def shell_call_types(*, records, code_cache):
    # ShellCallType members are static objects. Check the entire layout against
    # the RIP-relative publications in the type initializer.
    cctor = find_method_va(
        records=records,
        type_name=CALL_TYPE,
        method_name=".cctor",
        impl_flags=None,
    )
    fields = {
        name: int(
            field["offset_from_base"],
            base=16,
        )
        for name, field in records[CALL_TYPE]["fields"].items()
        if field["type"] == CALL_TYPE and "Static" in field["flags"]
    }
    stores = {
        x.ip_rel_memory_address
        for x in code_cache.decode(address=cctor)
        if x.mnemonic == Mnemonic.CMPXCHG and x.is_ip_rel_memory_operand
    }
    if not stores or not fields:
        return {}
    base = min(stores) - min(fields.values())
    slots = {name: base + offset for name, offset in fields.items()}
    return slots if set(slots.values()) == stores else {}


def resolve_action_methods(
    methods: Il2CppMethodCatalog,
    action_class: str,
    allowed_prefixes: tuple[str, ...],
) -> list[Il2CppMethod]:
    """Own methods plus non-overridden inherited methods in allowed namespaces."""
    own = list(methods.target_methods.get(action_class, ()))
    overridden = {
        method_stem(name=m.method_name)
        for m in own
        if not m.method_name.startswith((".ctor", ".cctor"))
    }
    output = list(own)
    for ancestor in methods.lineage(type_name=action_class)[1:]:
        if not ancestor.startswith(allowed_prefixes):
            continue
        anc_methods = methods.target_methods.get(ancestor, ())
        for m in anc_methods:
            if m.method_name.startswith((".ctor", ".cctor")):
                continue
            stem = method_stem(name=m.method_name)
            if stem not in overridden:
                output.append(m)
        overridden |= {
            method_stem(name=m.method_name)
            for m in anc_methods
            if not m.method_name.startswith((".ctor", ".cctor"))
        }
    return output


def resolve_ctor_chain(
    methods: Il2CppMethodCatalog,
    action_class: str,
    allowed_prefixes: tuple[str, ...],
) -> list[Il2CppMethod]:
    """Constructors from most-base allowed ancestor down to action_class."""
    chain: list[Il2CppMethod] = []
    lineage = methods.lineage(type_name=action_class)
    for owner in reversed(lineage):
        if owner != action_class and not owner.startswith(allowed_prefixes):
            continue
        ctors = [
            m
            for m in methods.target_methods.get(owner, ())
            if m.method_name.startswith(".ctor")
        ]
        chain.extend(ctors)
    return chain


class ShellGraph:
    """Scoped shell-entry index, MainParam child parser, and attack-RCOL verifier."""

    def __init__(
        self,
        *,
        shells: ShellCatalog,
        natives_directory: Path,
        resolution: ShellRequestResolution,
    ) -> None:
        self.shells = shells
        self.natives_directory = natives_directory.expanduser().resolve()
        self._by_index: dict[tuple[str, int], ShellEntryRecord] = {}
        self._by_hash: dict[tuple[str, int], list[ShellEntryRecord]] = {}
        for entry in shells.entries:
            self._by_index[(entry.source_scope, entry.entry_index)] = entry
            if entry.shell_name_hash > 0:
                self._by_hash.setdefault(
                    (entry.source_scope, entry.shell_name_hash), []
                ).append(entry)
        self._main_params: dict[tuple[str, int], MainParamInfo] = {}
        self._action_data = self.natives_directory / "STM/GameDesign/Player/ActionData"
        self._rcol_docs: dict[Path, dict[str, Any]] = {}
        self._limits_cache: dict[RequestSetIdentity, AttackParamLimits] = {}
        self._targets: dict[tuple[ShellEntryRecord, int], RequestSetIdentity] = {}
        for item in resolution.resolved:
            key = (item.entry, item.collision_id)
            target = self._targets.setdefault(key, item.request_set)
            if target.target_key != item.request_set.target_key:
                raise ValueError(
                    f"{item.entry.shell_list_path}[{item.entry.entry_index}] "
                    f"碰撞 {item.collision_id} 对应多个攻击 requestSet"
                )
        self._unresolved = {
            (item.source_scope, item.entry_index, item.collision_id): item
            for item in resolution.unresolved
        }

    def scope_entries(self, source_scope: str) -> list[ShellEntryRecord]:
        return [
            entry for entry in self.shells.entries if entry.source_scope == source_scope
        ]

    def entry_by_index(
        self, source_scope: str, entry_index: int
    ) -> ShellEntryRecord | None:
        return self._by_index.get((source_scope, entry_index))

    def resolve_child_hash(
        self,
        source_scope: str,
        child_hash: int,
        *,
        origin: str,
    ) -> ShellEntryRecord:
        if child_hash <= 0:
            raise ValueError(
                f"{origin} 引用的子弹体哈希无效 ({child_hash}) [scope={source_scope}]"
            )
        matches = self._by_hash.get((source_scope, child_hash), [])
        if not matches:
            raise ValueError(
                f"{origin} 引用的强制子弹体哈希 {child_hash} "
                f"在 {source_scope} 作用域内缺失"
            )
        if len(matches) != 1:
            names = ", ".join(f"[{e.entry_index}]{e.fixed_name}" for e in matches)
            raise ValueError(
                f"{origin} 引用的子弹体哈希 {child_hash} "
                f"在 {source_scope} 作用域内存在歧义 ({len(matches)} 项: {names})"
            )
        return matches[0]

    def main_param_info(self, entry: ShellEntryRecord) -> MainParamInfo:
        key = (entry.source_scope, entry.entry_index)
        cached = self._main_params.get(key)
        if cached is not None:
            return cached
        if not entry.main_param_path.strip():
            info = MainParamInfo(
                path="",
                life_sec=None,
                raw_tsugiya_atk_rates=(),
                child_links=(),
            )
            self._main_params[key] = info
            return info
        main_path = self.natives_directory / "STM" / (entry.main_param_path + ".3.json")
        if not main_path.is_file():
            raise FileNotFoundError(
                f"{entry.source_scope}[{entry.entry_index}] 缺少 MainParam 资源: "
                f"{entry.main_param_path}"
            )
        document = json.loads(main_path.read_text(encoding="utf-8"))
        life_sec: float | None = None
        atk_rates: tuple[object, ...] = ()
        child_links: list[ChildShellLink] = []

        def visit_mini(mini_type: str, body: object) -> None:
            nonlocal life_sec, atk_rates
            if not isinstance(body, dict):
                if mini_type in _CHILD_MINI_PARAM_TRIGGERS:
                    raise ValueError(
                        f"{entry.main_param_path} {mini_type} 缺少 _ShellNameHash"
                    )
                return
            if mini_type == "ace.cShellminiParamCommon":
                val = body.get("_LifeSec")
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    if val > 0 and isfinite(val):
                        life_sec = float(val)
            elif mini_type == "app.cShellminiParamPlWp11Arrow":
                if "_TsugiyaAtkRate" in body:
                    raw_rates = body["_TsugiyaAtkRate"]
                    if not isinstance(raw_rates, list):
                        raise ValueError(
                            f"{entry.main_param_path} 的 _TsugiyaAtkRate 不是数组"
                        )
                    atk_rates = tuple(raw_rates)
            trigger_kind = _CHILD_MINI_PARAM_TRIGGERS.get(mini_type)
            if trigger_kind is not None:
                custom_idx: int | None = None
                custom_name: str | None = None
                delay = None
                if trigger_kind == "delay":
                    delay = body["_DelayTime"]
                    if (
                        type(delay) not in (int, float)
                        or not isfinite(delay)
                        or delay < 0
                    ):
                        raise ValueError(
                            f"{entry.main_param_path} 的 _DelayTime 无效 ({delay!r})"
                        )
                if trigger_kind == "custom":
                    custom_idx, custom_name = parse_enum_pair(
                        value=body.get("_ShellIndex")
                    )
                hashes = _extract_child_shell_hashes(
                    body=body,
                    origin=f"{entry.main_param_path} {mini_type}",
                )
                for child_hash in hashes:
                    child_links.append(
                        ChildShellLink(
                            trigger_kind=trigger_kind,
                            child_hash=child_hash,
                            mini_param_type=mini_type,
                            custom_index=custom_idx,
                            custom_index_name=custom_name or None,
                            delay_seconds=delay,
                        )
                    )

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                mini_list = node.get("_ShellMiniParams")
                if isinstance(mini_list, list):
                    for item in mini_list:
                        if isinstance(item, dict):
                            for mini_type, body in item.items():
                                visit_mini(
                                    mini_type=mini_type,
                                    body=body,
                                )
                common = node.get("_CommonParam")
                if isinstance(common, dict):
                    for mini_type, body in common.items():
                        if isinstance(body, dict) and life_sec is None:
                            visit_mini(
                                mini_type=mini_type,
                                body=body,
                            )
                for key_name, value in node.items():
                    if key_name not in ("_ShellMiniParams", "_CommonParam"):
                        walk(node=value)
            elif isinstance(node, list):
                for item in node:
                    walk(node=item)

        walk(node=document)
        info = MainParamInfo(
            path=entry.main_param_path,
            life_sec=life_sec,
            raw_tsugiya_atk_rates=atk_rates,
            child_links=tuple(child_links),
        )
        self._main_params[key] = info
        return info

    def primary_collision_id(self, entry: ShellEntryRecord) -> int | None:
        primary = {
            ref.collision_id
            for ref in entry.collision_references
            if ref.role == "primary"
        }
        if len(primary) > 1:
            raise ValueError(
                f"{entry.shell_list_path}[{entry.entry_index}] 主碰撞有歧义"
            )
        if len(primary) == 1:
            return next(iter(primary))
        if not entry.collision_references and len(entry.collision_ids) == 1:
            return entry.collision_ids[0]
        return None

    def _attack_request_set(
        self,
        *,
        entry: ShellEntryRecord,
        collision_id: int | None,
    ) -> RequestSetIdentity | None:
        cid = (
            self.primary_collision_id(entry=entry)
            if collision_id is None
            else collision_id
        )
        label = f"{entry.shell_list_path}[{entry.entry_index}] {entry.fixed_name} 碰撞 {cid}"
        issue = self._unresolved.get((entry.source_scope, entry.entry_index, -1))
        if issue and issue.reason in ("prefab_path_missing", "prefab_not_resolved"):
            raise ValueError(f"{label} 缺少必需的 PFB {entry.prefab_path}")
        if cid is None:
            return None
        issue = (
            self._unresolved.get((entry.source_scope, entry.entry_index, cid)) or issue
        )
        if issue is not None:
            if issue.reason == "rcol_request_set_not_found" and issue.rcol_resources:
                # Candidate selectors include carriers, damage sensors and IDs
                # absent from this RCOL. Keep the diagnostic, never borrow an ID.
                for resource in issue.rcol_resources:
                    path = self._action_data / relative_rcol_path(path=resource)
                    files = list(path.parent.glob(path.name + ".*.json"))
                    if not files:
                        raise FileNotFoundError(f"{label} 缺少必需的 RCOL {resource}")
                    if len(files) != 1:
                        raise ValueError(f"{label} RCOL {resource} 有多个版本 {files}")
                return None
            if issue.reason == "prefab_has_no_rcol_resource":
                return None
            raise ValueError(
                f"{label} 无法唯一解析攻击目标 ({issue.reason}, {issue.rcol_resources})"
            )
        target = self._targets.get((entry, cid))
        if target is None:
            raise ValueError(f"{label} 缺少攻击 requestSet")
        return target

    def has_unique_attack_request_set(
        self,
        entry: ShellEntryRecord,
        collision_id: int | None = None,
    ) -> bool:
        return (
            self._attack_request_set(
                entry=entry,
                collision_id=collision_id,
            )
            is not None
        )

    def attack_param_limits(
        self,
        entry: ShellEntryRecord,
        collision_id: int | None = None,
    ) -> AttackParamLimits | None:
        rs = self._attack_request_set(
            entry=entry,
            collision_id=collision_id,
        )
        if rs is None:
            return None
        if rs in self._limits_cache:
            return self._limits_cache[rs]
        rcol_file = self._action_data / rs.rcol
        doc = self._rcol_docs.get(rcol_file)
        if doc is None:
            doc = json.loads(rcol_file.read_text(encoding="utf-8"))
            self._rcol_docs[rcol_file] = doc
        rows = doc["requestSets"]
        ordinal = rs.source_request_set_ordinal
        label = f"{rs.rcol} requestSets[{ordinal}]"
        if not 0 <= ordinal < len(rows):
            raise ValueError(f"{label} 超出源数组范围")
        row = rows[ordinal]
        if row["requestSetID"] != rs.request_set_id or row["keyHash"] != rs.key_hash:
            raise ValueError(
                f"{label} 与目标 requestSetID={rs.request_set_id}, keyHash={rs.key_hash} 不一致"
            )
        param = row["userData"][rs.user_data_type]
        result = AttackParamLimits(
            battle_riding_attack_type=enum_name(
                value=param.get("_BattleRidingAttackType")
            ),
            is_raw_scar_limit=bool(param.get("_IsRawScarLimit", False)),
            is_weak_point_limit=bool(param.get("_IsWeakPointLimit", False)),
        )
        self._limits_cache[rs] = result
        return result


def _extract_child_shell_hashes(*, body: dict[str, Any], origin: str) -> list[int]:
    hashes: list[int] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, param in node.items():
                if key != "ace.cChildShellGenerateParam":
                    walk(node=param)
                    continue
                if not isinstance(param, dict) or "_ShellNameHash" not in param:
                    raise ValueError(f"{origin} 的 {key} 缺少 _ShellNameHash")
                value = param["_ShellNameHash"]
                if type(value) is not int or value <= 0:
                    raise ValueError(
                        f"{origin} 的 {key}._ShellNameHash 无效 ({value!r})"
                    )
                hashes.append(value)
        elif isinstance(node, list):
            for item in node:
                walk(node=item)

    walk(node=body)
    if not hashes:
        raise ValueError(
            f"{origin} 缺少子弹体引用 ace.cChildShellGenerateParam._ShellNameHash"
        )
    return hashes


def make_shell_condition(
    *,
    trigger: str,
    mode: str | None = None,
    phase: str | None = None,
    shell_type: str | None = None,
    charge_level: int | None = None,
    lifetime_seconds: float | None = None,
    requires: list[str] | tuple[str, ...] | None = None,
    excluded: list[str] | tuple[str, ...] | None = None,
    rate: float | None = None,
) -> dict[str, object]:
    """Construct one validated, pure-semantic shell_path condition object."""
    condition: dict[str, object] = {
        "kind": "shell_path",
        "trigger": trigger,
    }
    if mode is not None:
        condition["mode"] = mode
    if phase is not None:
        condition["phase"] = phase
    if shell_type is not None:
        condition["shellType"] = shell_type
    if charge_level is not None:
        condition["chargeLevel"] = int(charge_level)
    for field, value in (("lifetimeSeconds", lifetime_seconds), ("rate", rate)):
        if value is not None:
            if type(value) not in (int, float) or not isfinite(value) or value <= 0:
                raise ValueError(f"{trigger} 条件 {field} 必须是有限正数 ({value!r})")
            condition[field] = value
    if requires:
        dedup_req = list(dict.fromkeys(str(item) for item in requires if item))
        if dedup_req:
            condition["requires"] = dedup_req
    if excluded:
        dedup_exc = list(dict.fromkeys(str(item) for item in excluded if item))
        if dedup_exc:
            condition["excluded"] = dedup_exc
    return condition
