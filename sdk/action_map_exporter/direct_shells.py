"""Literal Weapon.createShell indices in action methods or one handling call."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from iced_x86 import Decoder, FlowControl, Mnemonic, Register, RegisterExt

from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionSeed
from .motion_fields import _WRITES
from .pe import PeImage
from .scanners import _function_length, _IMMEDIATE_KINDS, _INSTRUCTION_INFO
from .shared.native_validation import _function_ranges, _method
from .shell_requests import ShellRequestResolution
from .shells import ShellCatalog

EXTRA_TYPES: set[str] = {"app.Weapon"}


def _calls(*, code, targets):
    """Only follow local control flow from entry, never code after a return."""
    if not any(i.is_call_near and i.near_branch_target in targets for i in code):
        return []
    positions = {i.ip: n for n, i in enumerate(code)}
    pending = [0]
    visited = set()
    calls = []
    while pending:
        n = pending.pop()
        while n < len(code) and n not in visited:
            visited.add(n)
            i = code[n]
            if i.is_call_near and i.near_branch_target in targets:
                calls.append(n)
            if i.flow_control in (
                FlowControl.CONDITIONAL_BRANCH,
                FlowControl.UNCONDITIONAL_BRANCH,
            ):
                if i.near_branch_target in positions:
                    pending.append(positions[i.near_branch_target])
            if i.flow_control not in (
                FlowControl.NEXT,
                FlowControl.CONDITIONAL_BRANCH,
                FlowControl.CALL,
                FlowControl.INDIRECT_CALL,
            ):
                break
            n += 1
    return sorted(calls)


def _literal(*, code, site):
    """The last writer must be in the call's own basic block (RDX is this)."""
    joins = {
        i.near_branch_target
        for i in code
        if i.flow_control
        in (FlowControl.CONDITIONAL_BRANCH, FlowControl.UNCONDITIONAL_BRANCH)
    }
    for i in reversed(code[:site]):
        if i.next_ip in joins or i.flow_control != FlowControl.NEXT:
            break
        if not any(
            reg.access in _WRITES
            and RegisterExt.full_register(register=reg.register) == Register.R8
            for reg in _INSTRUCTION_INFO.info(instruction=i).used_registers()
        ):
            continue
        if i.op0_register not in (Register.R8D, Register.R8):
            break
        if i.mnemonic == Mnemonic.MOV and i.op1_kind in _IMMEDIATE_KINDS:
            return i, i.immediate(1) & 0xFFFFFFFF
        if i.mnemonic == Mnemonic.XOR and i.op1_register == i.op0_register:
            return i, 0
        break
    return None


def _has_attack(*, entry, resolution, natives_directory):
    # RequestSetCatalog deliberately excludes receiver-only DamageParam.
    # Retain the resolver's original reason, but never confuse a missing
    # resource or an ambiguous key with a non-attacking shell.
    primary = {
        ref.collision_id for ref in entry.collision_references if ref.role == "primary"
    }
    for item in resolution.unresolved:
        if (
            item.source_scope != entry.source_scope
            or item.entry_index != entry.entry_index
        ):
            continue
        if item.collision_id != -1 and item.collision_id not in primary:
            continue
        if item.reason in {"prefab_not_resolved", "rcol_request_set_ambiguous"}:
            raise ValueError(
                f"{item.source_scope}[{item.entry_index}] {item.prefab_path} #{item.collision_id} {item.reason}"
            )
        if item.reason == "rcol_request_set_not_found":
            for path in item.rcol_resources:
                resource = natives_directory / "STM" / path
                matches = list(resource.parent.glob(resource.name + ".*.json"))
                if not matches:
                    raise FileNotFoundError(f"{item.prefab_path} 缺少碰撞资源 {path}")
                if len(matches) > 1:
                    raise ValueError(f"{item.prefab_path} 对应多个碰撞资源 {matches}")
        return False
    targets = {
        item.request_set.target_key
        for item in resolution.resolved
        if item.entry == entry and item.collision_id in primary
    }
    if len(targets) != 1:
        raise ValueError(
            f"{entry.shell_list_path}[{entry.entry_index}] 主碰撞 {primary} 匹配到 {len(targets)} 项"
        )
    return True


def scan(
    *,
    image: PeImage,
    methods: Il2CppMethodCatalog,
    records: dict,
    actions: list[ActionSeed],
    shells: ShellCatalog,
    natives_directory: Path,
    resolution: ShellRequestResolution,
) -> list[dict]:
    create = _method(
        records=records,
        identity=dict(
            type="app.Weapon",
            method="createShell",
            parameters=[
                "System.Int32",
                "app.cShellShootingInfo",
                "System.Action`1<ace.ShellBase>",
            ],
            parameterModifiers=[None, None, None],
            returns="ace.ShellBase",
            implFlags="HasThis",
        ),
    )
    entries = {(e.source_scope, e.entry_index): e for e in shells.entries}
    # A caller with a real CALL has unwind information. Bound the body by
    # both the PE runtime function and the next IL2CPP method.
    ranges = dict(_function_ranges(image=image))

    def decode(method):
        address = method.function_address
        start = image.rva(address=address)
        if start not in ranges:
            return []
        size = _function_length(
            addresses=methods.function_addresses,
            address=address,
            maximum=ranges[start] - start,
        )
        raw = image.read_function_bytes(
            virtual_address=address,
            requested_length=size,
        )
        if len(raw) != size:
            raise ValueError(f"{method.type_name}.{method.method_name} 函数字节不完整")
        if b"\xe8" not in raw:
            return []
        return list(
            Decoder(
                bitness=64,
                data=raw,
                ip=address,
            )
        )

    output = []
    pending = set()

    def emission(*, scope, method, code, sites):
        for site in sites:
            literal = _literal(
                code=code,
                site=site,
            )
            if literal is None:
                continue
            writer, index = literal
            if (scope, index) not in entries:
                raise ValueError(
                    f"{method.type_name}.{method.method_name} createShell 引用了不存在的 {scope} 弹体下标 {index}"
                )
            entry = entries[scope, index]
            if not _has_attack(
                entry=entry,
                resolution=resolution,
                natives_directory=natives_directory,
            ):
                continue
            if len(sites) != 1:
                pending.add((entry, "multiple_create_shell_sites_require_selection"))
                continue
            if not entry.prefab_path or entry.target_scope not in (scope, "Ammo"):
                pending.add((entry, "direct_shell_prefab_scope_unresolved"))
                continue
            yield entry, dict(
                producerType=method.type_name,
                producerMethod=method.method_name,
                functionAddress=hex(method.function_address),
                indexInstructionAddress=hex(writer.ip),
                indexInstruction=str(writer),
                entryIndex=index,
                createShellCall=hex(code[site].ip),
                createShellTarget=hex(create),
            )

    by_scope = defaultdict(list)
    for action in actions:
        if action.class_name.startswith(
            (f"app.{action.scope}Action.", f"app.{action.scope}SubAction.")
        ):
            by_scope[action.scope].append(action)
    for scope, owners in by_scope.items():
        handling = f"app.cHunter{scope}Handling"
        helpers = {}
        for method in methods.target_methods.get(handling, ()):
            code = decode(method=method)
            sites = _calls(
                code=code,
                targets={create},
            )
            for path in emission(
                scope=scope,
                method=method,
                code=code,
                sites=sites,
            ):
                if method.function_address in helpers:
                    raise ValueError(
                        f"{handling} 弹体辅助方法地址不唯一 {method.function_address:#x}"
                    )
                helpers[method.function_address] = path

        targets = {create, *helpers}
        for action in owners:
            for method in methods.target_methods.get(action.class_name, ()):
                code = decode(method=method)
                calls = _calls(
                    code=code,
                    targets=targets,
                )
                direct = [n for n in calls if code[n].near_branch_target == create]
                paths = list(
                    emission(
                        scope=scope,
                        method=method,
                        code=code,
                        sites=direct,
                    )
                )
                for n in calls:
                    call = code[n]
                    if call.near_branch_target == create:
                        continue
                    entry, proof = helpers[call.near_branch_target]
                    paths.append(
                        (
                            entry,
                            {
                                **proof,
                                "actionMethod": method.method_name,
                                "actionFunctionAddress": hex(method.function_address),
                                "handlingCall": hex(call.ip),
                            },
                        )
                    )
                for entry, evidence in paths:
                    output.append(
                        dict(
                            action=action,
                            entry=entry,
                            conditions=[{"kind": "shell_path", "trigger": "direct"}],
                            evidence=evidence,
                        )
                    )
    output.extend(
        dict(
            entry=entry,
            reason=reason,
        )
        for entry, reason in sorted(
            pending,
            key=lambda pair: (pair[0].source_scope, pair[0].entry_index, pair[1]),
        )
    )
    return output
