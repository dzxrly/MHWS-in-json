"""Resolve version-independent native identities to one build's addresses.

A symbol is declared once in ``config.SYMBOL_SPECS`` and resolved for the
current build into ``data/profile.json``:

* ``Method`` - an IL2CPP method found by type, name without its numeric
  suffix and, when overloaded, parameter types.
* ``Helper`` - an unnamed function found by its relocation-masked opening
  bytes, optionally restricted to direct callees of named anchor symbols.
* ``BTableTypeSlot`` - a type pointer read by an enemy BTable Export method.
* ``Reviewed`` - a global or constant carried from the previous profile and
  flagged for manual review whenever the build changes.

Every function also gets a relocation-insensitive ``normalizedSha256`` over
its whole body: internal branch targets become offsets, external call/jump
targets become stable identities (a named method's type, suffix-free name and
parameter types; otherwise the callee's own one-level digest), and RIP-relative
displacements become ``REL``. Equal digests mean the same code and the same
callees modulo layout, which lets evidence rows move to a new build. Static
data and jump-table contents behind ``REL`` are not covered.
"""

from dataclasses import dataclass
import hashlib
import re

from .pe import SECTION_EXECUTABLE


@dataclass(frozen=True)
class Method:
    type: str
    name: str
    params: tuple = None


@dataclass(frozen=True)
class Helper:
    anchors: tuple = ()
    exclude: tuple = ()


@dataclass(frozen=True)
class BTableTypeSlot:
    type: str
    method: str


@dataclass(frozen=True)
class Reviewed:
    note: str


PATTERN_LENGTHS = (24, 40, 64, 96, 128)
# Version of the normalized-digest rules; digests of different schemes never
# compare equal, so profiles from an older scheme must be regenerated.
DIGEST_SCHEME = 3
RIP_RELATIVE = re.compile(r"rip ([+-]) 0x[0-9a-f]+")


def method_stem(name):
    return re.sub(r"\d+$", "", name)


def _decoder():
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64

    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    return decoder


def instructions(pe, start, end=None):
    end = end or pe.end(start)
    return list(_decoder().disasm(pe.read(start, end - start), start)), end


def _branch_target(ins):
    from capstone import CS_GRP_CALL, CS_GRP_JUMP, CS_OP_IMM

    if (ins.group(CS_GRP_CALL) or ins.group(CS_GRP_JUMP)) and ins.operands:
        operand = ins.operands[0]
        if operand.type == CS_OP_IMM:
            return operand.imm
    return None


def direct_callees(pe, start):
    body, end = instructions(pe, start)
    return {
        target
        for ins in body
        if (target := _branch_target(ins)) is not None and not start <= target < end
    }


class CallNames:
    """Stable, version-independent identities of external call targets."""

    def __init__(self, pe, metadata, catalog):
        self.pe, self.metadata, self.catalog = pe, metadata, catalog
        self.cache = {}

    def __call__(self, address):
        if address not in self.cache:
            aliases = self.catalog.get(address)
            if aliases:
                names = []
                for owner, method in aliases:
                    details = (
                        (self.metadata.get(owner) or {})
                        .get("methods", {})
                        .get(method, {})
                    )
                    params = ",".join(
                        p.get("type", "") for p in details.get("params", [])
                    )
                    names.append(f"{owner}.{method_stem(method)}({params})")
                self.cache[address] = "M:" + "|".join(sorted(set(names)))
            else:
                # An unnamed callee is identified by its own body, one level deep.
                self.cache[address] = "H:" + normalized_digest(self.pe, address)[:16]
        return self.cache[address]


def normalized_digest(pe, start, end=None, names=None):
    """``names`` maps external targets to identities; without it they read EXT."""
    body, end = instructions(pe, start, end)
    lines = []
    for ins in body:
        target = _branch_target(ins)
        if target is not None:
            if start <= target < end:
                operand = f"+{target - start:#x}"
            else:
                operand = names(target) if names is not None else "EXT"
        else:
            operand = RIP_RELATIVE.sub(r"rip \1 REL", ins.op_str)
        lines.append(f"{ins.mnemonic} {operand}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def native_digest(pe, start, end):
    return hashlib.sha256(pe.read(start, end - start)).hexdigest()


def masked_pattern(pe, start, length):
    """A locator window, independent of the function's semantic proof range.

    A short routine can need neighboring bytes to locate its entry uniquely.
    Those bytes grant no additional semantic coverage to its function digest.
    """
    from capstone import CS_OP_MEM

    body, _ = instructions(pe, start, start + length + 15)
    result = []
    for ins in body:
        raw = list(ins.bytes)
        if _branch_target(ins) is not None and ins.imm_size:
            for k in range(ins.imm_offset, ins.imm_offset + ins.imm_size):
                raw[k] = None
        if ins.disp_size and any(
            o.type == CS_OP_MEM and ins.reg_name(o.mem.base) == "rip"
            for o in ins.operands
        ):
            for k in range(ins.disp_offset, ins.disp_offset + ins.disp_size):
                raw[k] = None
        result.extend(raw)
        if len(result) >= length:
            break
    return "".join("??" if b is None else f"{b:02x}" for b in result)


def scan_pattern(pe, pattern):
    expression = re.compile(
        b"".join(
            (
                b"."
                if pattern[i : i + 2] == "??"
                else re.escape(bytes.fromhex(pattern[i : i + 2]))
            )
            for i in range(0, len(pattern), 2)
        ),
        re.S,
    )
    hits = []
    # Only code sections: the dumped EXE also holds a decrypted copy of the
    # protector's runtime in a data section.
    for (virtual_size, virtual_address, raw_size, raw), flags in zip(
        pe.sections, pe.section_flags
    ):
        if not flags & SECTION_EXECUTABLE:
            continue
        for match in expression.finditer(pe.data, raw, raw + raw_size):
            hits.append(pe.base + virtual_address + match.start() - raw)
    return hits


def find_method(metadata, spec):
    record = metadata.get(spec.type) or {}
    matches = [
        (name, details)
        for name, details in record.get("methods", {}).items()
        if method_stem(name) == spec.name
        and (
            spec.params is None
            or tuple(p.get("type") for p in details.get("params", [])) == spec.params
        )
    ]
    if len(matches) != 1:
        raise ValueError(
            f"方法符号无法唯一定位：{spec.type}.{spec.name}（{len(matches)}）"
        )
    name, details = matches[0]
    return name, int(details["function"], 16)


def _function_record(pe, address, names=None, **extra):
    end = pe.end(address)
    return dict(
        address=hex(address),
        end=hex(end),
        normalizedSha256=normalized_digest(pe, address, end, names),
        **extra,
    )


def _helper_candidates(pe, spec, pattern, resolved):
    hits = set(scan_pattern(pe, pattern)) if pattern else None
    for anchor in spec.anchors:
        callees = direct_callees(pe, int(resolved[anchor]["address"], 16))
        hits = callees if hits is None else hits & callees
    for name in spec.exclude:
        hits.discard(int(resolved[name]["address"], 16))
    return sorted(hits or ())


def _unique_pattern(pe, address, spec, resolved):
    for length in PATTERN_LENGTHS:
        pattern = masked_pattern(pe, address, length)
        if _helper_candidates(pe, spec, pattern, resolved) == [address]:
            return pattern
    raise ValueError(f"无法为辅助函数生成唯一特征：{address:#x}")


def _btable_type_slot(spec, metadata, pe, names):
    from capstone import CS_OP_MEM, CS_OP_REG
    from capstone.x86 import X86_REG_RIP

    record = metadata.get(name=spec.type) or {}
    pointer = int(
        record.get("address") or "0",
        base=16,
    )
    if not pointer or not pe.contains(address=pointer):
        raise ValueError(f"IL2CPP 类型地址为空或不在映像内：{spec.type}")
    if names is None or not names.catalog:
        raise ValueError(f"缺少行为表方法索引：{spec.type}")

    # A relocated dump can contain runtime pointers while IL2CPP uses the
    # preferred image base. Count both representations before accepting a slot.
    runtime = getattr(
        pe,
        "runtime_base",
        pe.base,
    ) + (pointer - pe.base)
    slots = set()
    for value in {pointer, runtime}:
        raw_pointer = value.to_bytes(
            length=8,
            byteorder="little",
        )
        pattern = re.compile(pattern=re.escape(pattern=raw_pointer))
        for (_, rva, size, raw), flags in zip(
            pe.sections,
            pe.section_flags,
        ):
            if flags & SECTION_EXECUTABLE:
                continue
            for match in pattern.finditer(
                string=pe.data,
                pos=raw,
                endpos=raw + size,
            ):
                slot = pe.base + rva + match.start() - raw
                if slot % 8 == 0:
                    slots.add(slot)
    if len(slots) != 1:
        candidates = ", ".join(hex(address) for address in sorted(slots))
        raise ValueError(
            f"行为表类型槽无法唯一定位：{spec.type}（{len(slots)}）{candidates}"
        )
    slot = slots.pop()
    actual = int.from_bytes(
        bytes=pe.read(
            address=slot,
            size=8,
        ),
        byteorder="little",
    )
    if hasattr(
        pe,
        "normalize",
    ):
        actual = pe.normalize(address=actual)
    if actual != pointer:
        raise ValueError(f"行为表类型槽 {slot:#x} 与 IL2CPP 类型地址冲突：{spec.type}")

    # Decode from a known method boundary, never from a byte-pattern hit.
    export = re.compile(pattern=r"app\.Em\d+_\d+_BTable_\w+_Export")
    method = re.compile(pattern=spec.method)
    for start, aliases in names.catalog.items():
        if not any(
            owner.startswith("app.Em")
            and export.fullmatch(string=owner)
            and method.fullmatch(string=name)
            for owner, name in aliases
        ):
            continue
        body, _ = instructions(
            pe=pe,
            start=start,
        )
        for ins in body:
            if ins.mnemonic not in ("mov", "cmp") or len(ins.operands) != 2:
                continue
            reg, mem = ins.operands
            if ins.mnemonic == "cmp" and reg.type == CS_OP_MEM:
                reg, mem = mem, reg
            if (
                reg.type == CS_OP_REG
                and mem.type == CS_OP_MEM
                and mem.size == 8
                and mem.mem.base == X86_REG_RIP
                and ins.address + ins.size + mem.mem.disp == slot
            ):
                return slot
    raise ValueError(f"敌人行为表 {spec.method} 未读取类型槽 {slot:#x}：{spec.type}")


def resolve_symbols(specs, metadata, pe, previous, names=None):
    """Resolve all specs; ``previous`` is the last reviewed profile document.

    ``report["reviewed"]`` lists the carried constants; the caller asks for their
    review when the build changed.
    """
    old = previous.get("symbols", {})
    resolved, report = {}, dict(moved=[], changed=[], reviewed=[])
    priority = {Method: 0, Helper: 1, BTableTypeSlot: 2, Reviewed: 3}
    order = sorted(
        specs,
        key=lambda n: priority[type(specs[n])],
    )
    for name in order:
        spec = specs[name]
        before = old.get(name, {})
        if isinstance(spec, Method):
            method, address = find_method(metadata, spec)
            record = _function_record(pe, address, names, type=spec.type, method=method)
        elif isinstance(spec, Helper):
            candidates = _helper_candidates(pe, spec, before.get("pattern"), resolved)
            if len(candidates) != 1:
                raise ValueError(
                    f"辅助函数特征不唯一或失效：{name}（{len(candidates)}）"
                )
            address = candidates[0]
            pattern = _unique_pattern(pe, address, spec, resolved)
            record = _function_record(
                pe,
                address,
                names,
                pattern=pattern,
                patternRole="locator_only",
                patternLength=len(pattern) // 2,
            )
        elif isinstance(
            spec,
            BTableTypeSlot,
        ):
            slot = _btable_type_slot(
                spec=spec,
                metadata=metadata,
                pe=pe,
                names=names,
            )
            record = dict(value=hex(slot))
        else:
            if "value" not in before:
                raise ValueError(f"人工核对常量缺少上一版本取值：{name}")
            record = dict(value=before["value"], note=spec.note)
            report["reviewed"].append(name)
        if isinstance(
            spec,
            BTableTypeSlot,
        ):
            moved = before.get("value") != record["value"]
        else:
            moved = before.get("address") not in (None, record.get("address"))
        if moved:
            report["moved"].append(name)
        if previous.get("digestScheme") == DIGEST_SCHEME and before.get(
            "normalizedSha256"
        ) not in (None, record.get("normalizedSha256")):
            report["changed"].append(name)
        resolved[name] = record
    return resolved, report


def evidence_rows(value, found=None):
    """Every native evidence row nested anywhere in a JSON document."""
    found = [] if found is None else found
    if isinstance(value, dict):
        if {"type", "method", "address", "end"} <= set(value):
            found.append(value)
        for item in value.values():
            evidence_rows(item, found)
    elif isinstance(value, list):
        for item in value:
            evidence_rows(item, found)
    return found


def evidence_key(row):
    return row["type"] + "::" + method_stem(row["method"])
