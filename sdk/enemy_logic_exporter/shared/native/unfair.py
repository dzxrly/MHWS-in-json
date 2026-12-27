"""OBT evidence for the parameterless Unfair check and its later consumers."""

from functools import lru_cache
import struct

from ..config import EVIDENCE_KEYS, UNFAIR_ACTIVE_FIELD, UNFAIR_ROUTINE_COMMAND, symbol
from ..logic.command_effects import receipt, verify_command_effects
from .symbols import Method, find_method, instructions, method_stem


@lru_cache(maxsize=1)
def unfair_receipt():
    """Expose only the checked method identities and data used by the rule."""
    proof = receipt(filename="unfair_routine.v1.json")
    owner, field = UNFAIR_ACTIVE_FIELD.rsplit(
        sep=".",
        maxsplit=1,
    )
    helpers = proof["helpers"]
    # Use the same RIP data as the verifier. The stage IDs and static area
    # numbers are different domains, even when their numeric values overlap.
    values = {
        check["constant"]: bytes.fromhex(check["valueBytes"])
        for check in helpers["qualification"]["ripChecks"]
        if "constant" in check
    }
    stages = proof["enumMembers"]["app.FieldDef.STAGE"]
    return dict(
        evidence=[
            {key: row[key] for key in EVIDENCE_KEYS}
            for row in (proof["commands"][UNFAIR_ROUTINE_COMMAND], *helpers.values())
        ],
        queryContract=proof["queryContract"],
        constants=dict(
            activeOffset=int(
                proof["layouts"][owner][field]["offset"],
                base=16,
            ),
            distanceSquared=struct.unpack(
                "<f",
                values["distanceSquared"],
            )[0],
            combatAreaLimit=int.from_bytes(
                bytes=values["InvalidAreaNo"],
                byteorder="little",
            ),
            specialAreas=[
                [
                    stages[stage],
                    int.from_bytes(
                        bytes=values[name],
                        byteorder="little",
                    ),
                ]
                for stage, name in proof["areaFields"].items()
            ],
        ),
    )


def verify_unfair_routine(pe, metadata):
    """Relocate by declaration and signature, then check current code and data."""
    from capstone import CS_OP_IMM, CS_OP_MEM

    proof = receipt(filename="unfair_routine.v1.json")
    rows = {**proof["commands"], **proof["helpers"]}
    targets = {}
    for key, row in rows.items():
        name, start = find_method(
            metadata=metadata,
            spec=Method(
                type=row["type"],
                name=method_stem(name=row["method"]),
                params=tuple(row["parameters"]),
            ),
        )
        if name != row["method"] or start != int(
            row["address"],
            base=16,
        ):
            raise ValueError("特殊应对方法身份变化：" + key)
        targets[key] = start

    for owner, members in proof["enumMembers"].items():
        fields = (metadata.get(name=owner) or {}).get("fields")
        for name, value in members.items():
            if not fields or name not in fields or fields[name].get("default") != value:
                raise ValueError(f"特殊应对枚举变化：{owner}.{name}")

    # Getters that delegate to an unnamed native body must still lead to the
    # same target as the inlined caller. For elapsed time compare RIP *slots*,
    # never the per-process pointers or the changing values held in them.
    targets["class_hierarchy_check"] = symbol(name="class_hierarchy_check")
    for key, row in rows.items():
        if not row.get("references"):
            continue
        start = targets[key]
        body, _ = instructions(
            pe=pe,
            start=start,
            end=int(
                row["end"],
                base=16,
            ),
        )
        sites = {ins.address - start: ins for ins in body}
        for offset, ref in row["references"].items():
            ins = sites.get(
                int(
                    offset,
                    base=16,
                )
            )
            if ins is None:
                raise ValueError(f"特殊应对引用指令缺失：{key}+{offset}")
            if "operand" not in ref:
                if (
                    ins.mnemonic not in ("call", "jmp")
                    or ins.operands[0].type != CS_OP_IMM
                ):
                    raise ValueError(f"特殊应对直接调用变化：{key}+{offset}")
                target = ins.operands[0].imm
            else:
                if ref["operand"] >= len(ins.operands):
                    raise ValueError(f"特殊应对引用操作数缺失：{key}+{offset}")
                operand = ins.operands[ref["operand"]]
                if (
                    operand.type != CS_OP_MEM
                    or ins.reg_name(reg_id=operand.mem.base) != "rip"
                    or operand.mem.index
                ):
                    raise ValueError(f"特殊应对 RIP 寻址变化：{key}+{offset}")
                target = ins.address + ins.size + operand.mem.disp + ref.get("add", 0)
            if targets.setdefault(ref["target"], target) != target:
                raise ValueError(f"特殊应对原生引用变化：{key}+{offset}")

    # TIMER.update is a boxed wrapper. The module invokes its unboxed body
    # directly, so checking only the wrapper would miss timer logic changes.
    timer = targets["timerBody"]
    timer_row = dict(
        proof["timerBody"],
        method=rows["timer"]["method"] + " (unboxed)",
        address=hex(timer),
        end=hex(pe.end(address=timer)),
    )
    verify_command_effects(
        pe=pe,
        metadata=metadata,
        proof={**proof, "helpers": {**proof["helpers"], "timerBody": timer_row}},
    )
    return True
