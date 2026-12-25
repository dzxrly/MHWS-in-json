"""Intermediate ACTION_ID writes inside Extend.convertAction, in native order."""

from functools import lru_cache
import json
from struct import unpack

from ..config import (
    EVIDENCE_DIR,
    EXISTS_SUFFIX,
    EXTEND_BASE_TYPE,
    VTABLE_METHODS_OFFSET,
    extend_types,
)
from ..models.roster import load_roster
from ..native.evidence import evidence
from ..native.symbols import instructions, method_stem
from .expressions import combined, compare, runtime
from .formula import ARRAY_DATA


@lru_cache(maxsize=1)
def _receipt():
    return json.loads(
        s=(EVIDENCE_DIR / "desire_conversion.v1.json").read_text(encoding="utf8")
    )


def _verify_body(pe, row, method):
    start = int(
        row["address"],
        base=16,
    )
    end = int(
        row["end"],
        base=16,
    )
    code = bytes.fromhex(row["nativeBytes"])
    if (
        int(
            method.get(
                "function",
                "0",
            ),
            base=16,
        )
        != start
        or end - start != len(code)
        or pe.read(
            address=start,
            size=len(code),
        )
        != code
    ):
        raise ValueError(f"受击转换原生实现变化：{row['type']}.{row['method']}")
    return instructions(
        pe=pe,
        start=start,
        end=end,
    )[0]


def _rip(instruction):
    operand = instruction.operands[1]
    if instruction.reg_name(reg_id=operand.mem.base) != "rip":
        raise ValueError("受击转换的动作常量来源变化")
    return instruction.address + instruction.size + operand.mem.disp


def _action_id(pe, address):
    data = pe.read(
        address=address,
        size=8,
    )
    if len(data) != 8:
        raise ValueError("无法读取受击转换的 ACTION_ID 常量")
    return unpack(
        "<ii",
        data,
    )


def _verify_getter(pe, metadata, row, method, selector):
    code = _verify_body(
        pe=pe,
        row=row,
        method=method,
    )
    # The ordinary getter copies a single RIP-relative qword to the return
    # buffer. In the indexed form LEA points to the table, not the action.
    if row["type"] == selector["type"]:
        field = metadata.fields(name=row["type"])[selector["field"]]
        if (
            code[2].operands[0].mem.disp
            != int(
                field["offset_from_base"],
                base=16,
            )
            or code[2].operands[1].imm != selector["value"]
        ):
            raise ValueError("受击转换的动作表选择条件变化")
        base = _rip(instruction=code[4]) + code[6].operands[1].mem.disp
        addresses = [base, base + (1 << code[5].operands[1].imm)]
    else:
        addresses = [_rip(instruction=code[1])]
    actual = [
        _action_id(
            pe=pe,
            address=address,
        )
        for address in addresses
    ]
    if actual != [(t["category"], t["index"]) for t in row["targets"]]:
        raise ValueError(f"受击转换的动作常量变化：{row['type']}.{row['method']}")


def _verify_slots(pe, metadata, owner, parent, getters, *, enemy_id="全体怪物"):
    proof = _receipt()
    record = metadata.get(name=owner) or {}
    if record.get("parent") != parent:
        raise ValueError(
            f"{enemy_id} 受击转换槽 8–11 的继承关系变化："
            f"{owner} 的父类应为 {parent}，实际为 {record.get('parent')}"
        )
    slots = {}
    for name, method in record.get(
        "methods",
        {},
    ).items():
        slot = str(object=method.get("vtable_index"))
        if slot not in proof["baseGetters"]:
            continue
        if slot in slots:
            raise ValueError(f"{enemy_id} 受击转换 {owner} 虚表槽 {slot} 重复")
        slots[slot] = (name, method)
    if slots.keys() != getters.keys():
        changed = sorted(
            slots.keys() ^ getters.keys(),
            key=int,
        )
        raise ValueError(
            f"{enemy_id} 受击转换 {owner} 虚表槽 {', '.join(changed)} 覆盖变化，"
            f"实际声明 {sorted(slots, key=int,)}，已核实 {sorted(getters, key=int,)}"
        )
    for slot, row in getters.items():
        name, method = slots[slot]
        if (
            row["type"] != owner
            or method_stem(name=name) != method_stem(name=row["method"])
            or method_stem(name=name)
            != method_stem(name=proof["baseGetters"][slot]["method"])
            or method.get("impl_flags") != "HasThis"
            or "Virtual"
            not in method.get(
                "flags",
                "",
            )
            or method.get("params")
            or method.get(
                "returns",
                {},
            ).get("type")
            != "ace.ACTION_ID"
        ):
            raise ValueError(
                f"{enemy_id} 受击转换槽 {slot} 的虚方法身份变化：{owner}.{name}"
            )
        _verify_getter(
            pe=pe,
            metadata=metadata,
            row=row,
            method=method,
            selector=proof["selector"],
        )


def verify_desire_conversion(pe, metadata):
    """Check the shared caller, both inherited slot pairs and earlier writes."""
    from .desire_recover import _method, receipt

    proof = _receipt()
    for owner, field, kind, offset in proof["fieldChecks"]:
        actual = metadata.fields(name=owner).get(
            field,
            {},
        )
        if actual.get("type") != kind or actual.get("offset_from_base") != offset:
            raise ValueError(f"受击转换字段布局变化：{owner}.{field}")
    for owner, values in proof["enumChecks"].items():
        enum = metadata.get(name=owner) or {}
        fields = enum.get(
            "fields",
            {},
        )
        if (
            enum.get("parent") != "System.Enum"
            or fields.get(
                "value__",
                {},
            ).get("type")
            != "System.Int32"
            or any(
                fields.get(
                    k,
                    {},
                ).get("default")
                != v
                for k, v in values.items()
            )
        ):
            raise ValueError("受击转换枚举变化：" + owner)

    # Reuse the reviewed caller bytes, including both 0x8000000080000000
    # tests per pair, the two manage-info calls and the subsequent writes.
    caller = next(
        row
        for row in receipt()["methods"]
        if row["type"] == EXTEND_BASE_TYPE and row["methodBaseName"] == "convertAction"
    )
    for row in (caller, proof["lookup"], proof["inequality"]):
        _, method = _method(
            metadata=metadata,
            row=row,
        )
        _verify_body(
            pe=pe,
            row=row,
            method=method,
        )
    if (
        VTABLE_METHODS_OFFSET != 0x40
        or ARRAY_DATA
        + proof["enumChecks"]["app.EnemyDef.FLAG_BIT"]["DONE_CONTEXT_SETUP_END"]
        != 0x27
    ):
        raise ValueError("受击转换的虚表或标志数组布局变化")

    if proof["baseGetters"].keys() != {"8", "9", "10", "11"}:
        raise ValueError("受击转换的基类虚表槽 8–11 证据不完整")
    _verify_slots(
        pe=pe,
        metadata=metadata,
        owner=EXTEND_BASE_TYPE,
        parent="System.Object",
        getters=proof["baseGetters"],
    )
    common = "app.cEnemyBossZakoExtend"
    _verify_slots(
        pe=pe,
        metadata=metadata,
        owner=common,
        parent=EXTEND_BASE_TYPE,
        getters={},
    )
    for enemy in load_roster()["enemies"]:
        # A variant can share its Combat table while owning a separate Extend.
        # A sparse receipt means no *expected* override. Check both classes
        # against IL2CPP even for a previously unseen roster entry.
        enemy_id = enemy["enemyId"]
        owner, species = extend_types(owner=enemy_id[:9].capitalize())
        _verify_slots(
            pe=pe,
            metadata=metadata,
            enemy_id=enemy_id,
            owner=species,
            parent=common,
            getters={},
        )
        _verify_slots(
            pe=pe,
            metadata=metadata,
            enemy_id=enemy_id,
            owner=owner,
            parent=species,
            getters=proof["overrides"].get(
                enemy_id,
                {},
            ),
        )
        write = proof["onConvertActionWrites"].get(enemy_id)
        if not write:
            continue
        _, method = _method(
            metadata=metadata,
            row=write,
        )
        if write["type"] != owner or method.get("vtable_index") != 42:
            raise ValueError(f"{enemy_id} 的 {owner}.onConvertAction 虚表槽 42 变化")
        code = _verify_body(
            pe=pe,
            row=write,
            method=method,
        )
        if "exceptActionIds" in write:
            # The first RIP load is the stack cookie. The other four are the
            # right operands of the full-width ACTION_ID inequality calls.
            loads = [i for i in code if i.mnemonic == "mov" and "rip" in i.op_str]
            actual = [
                _action_id(
                    pe=pe,
                    address=_rip(instruction=i),
                )
                for i in loads[1:]
            ]
            if actual != [tuple(pair) for pair in write["exceptActionIds"]]:
                raise ValueError("onConvertAction 的排除动作变化：" + owner)
    return True


def _earlier_write(row):
    condition = dict(
        kind="constant",
        value=True,
    )
    if "exceptActionIds" in row:
        # Require both halves of the actual cached/lookup result even when
        # one half alone would disprove every exception.
        def operand(field, value):
            return compare(
                key=f"onConvertAction:{field}",
                value=value,
                operator="ne",
                source=f"onConvertAction 输入 ace.ACTION_ID.{field}",
            )

        condition = combined(
            "all",
            operand(
                field="_Category",
                value=None,
            ),
            operand(
                field="_Index",
                value=None,
            ),
            *(
                combined(
                    "any",
                    operand(
                        field="_Category",
                        value=category,
                    ),
                    operand(
                        field="_Index",
                        value=index,
                    ),
                )
                for category, index in row["exceptActionIds"]
            ),
        )
    return dict(
        field=f"extend:{row['type']}.{row['field']}",
        value=row["value"],
        condition=condition,
        source=evidence(row=row),
    )


def _condition(attacker, flying, selector, alternative):
    target = "context:CombatEm.Target"
    manager = "ref0:" + target
    holder = manager + "/<Context>k__BackingField"
    checks = [
        compare(
            key="context:Hit.DamageActionType",
            value=162,
            source="Hit.DamageActionType == COMBAT_EM_VITAL0",
        ),
    ]
    for field in ("Category", "UniqueIndex"):
        checks.append(
            dict(
                kind="compare",
                operator="eq",
                left=runtime(
                    key=f"context:Hit.AttackerEmNow.{field}",
                    source=f"Hit.AttackerEmNow.{field}",
                ),
                right=runtime(
                    key=f"{target}.{field}",
                    source=f"CombatEm.Target.{field}",
                ),
            )
        )
    checks.extend(
        [
            compare(
                key=target + ".Category",
                value=1,
                source="getEnemyManageInfo 要求 TARGET_ACCESS_KEY.CATEGORY.ENEMY",
            ),
            runtime(
                key=manager + EXISTS_SUFFIX,
                source="getEnemyManageInfo(CombatEm.Target, false) != null",
            ),
            runtime(
                key=holder + EXISTS_SUFFIX,
                source="目标 cEnemyManageInfo.Context != null",
            ),
            runtime(
                key=holder + "._Em._FlagArray[DONE_CONTEXT_SETUP_END]",
                source="目标 cEnemyContext._FlagArray[7]",
            ),
            compare(
                key=holder + "._Em.Basic.EmID",
                value=attacker,
                source="目标 cEnemyContext.Basic.EmID",
            ),
            compare(
                key="context:StandState",
                value=1,
                operator="eq" if flying else "ne",
                source="自身 cEnemyContext.StandState 与 FLY 比较",
            ),
        ]
    )
    if selector:
        checks.append(
            compare(
                key=f"extend:{selector['type']}.{selector['field']}",
                value=selector["value"],
                operator="eq" if alternative else "ne",
                source=f"{selector['type']}.{selector['field']}",
            )
        )
    return combined(
        "all",
        *checks,
    )


def desire_conversion(enemy_id):
    """Return evaluable writes within a normally executing convertAction call."""
    proof = _receipt()
    if not any(row["enemyId"] == enemy_id for row in load_roster()["enemies"]):
        raise ValueError(f"受击转换未核实名单外的怪物 {enemy_id}")
    getters = proof["overrides"].get(
        enemy_id,
        {},
    )
    write = proof["onConvertActionWrites"].get(enemy_id)
    rules = []
    for first, attacker in ((8, 27), (10, 31)):
        # The verified inherited getters return Invalid (-1, -1). Only emit
        # confirmed pairs, never infer a getter for an absent receipt row.
        pair = [getters.get(str(object=slot)) for slot in (first, first + 1)]
        if None in pair or any(
            t["category"] < 0 or t["index"] < 0 for row in pair for t in row["targets"]
        ):
            continue
        for offset, row in enumerate(iterable=pair):
            for alternative, action in enumerate(iterable=row["targets"]):
                rules.append(
                    dict(
                        slot=first + offset,
                        attackerEmId=attacker,
                        condition=_condition(
                            attacker=attacker,
                            flying=bool(offset),
                            selector=(
                                proof["selector"] if len(row["targets"]) > 1 else None
                            ),
                            alternative=alternative,
                        ),
                        actionId=dict(action),
                        source=evidence(row=row),
                    )
                )
    return dict(
        onConvertActionWrites=[_earlier_write(row=write)] if write else [],
        rules=rules,
        after="onConvertAction",
        before=["SWIM", "DYING", "FieldPitfall"],
        finalActionIdentityKnown=False,
    )
