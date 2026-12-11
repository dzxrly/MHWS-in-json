"""Offline analysis entry for EM0152_00_0; no inferred or placeholder graph."""

ENEMY_ID = "EM0152_00_0"
NATIVE_OWNER = "Em0152_00"

# Enchant checks over cEm0152_00Extend EnchantTypeArmLeft
# (+0x15c) and EnchantTypeArmRight (+0x170), compared as int (NONE = -1).
# cCheckEnchantAny: left != NONE, or right != NONE. cCheckEnchantType by
# _EditEnchantPartType: ARM_LEFT left == type, ARM_RIGHT right == type,
# ARM_BOTH both == type; other part values return false.
EXTEND = "app.cEm0152_00Extend"
ENCHANT_TYPES = {"NONE": -1, "NORMAL": 0, "FULGURITE": 1, "SOIL": 2}
ENCHANT_FIELDS = {
    "ARM_LEFT": ("extend:<EnchantTypeArmLeft>k__BackingField",),
    "ARM_RIGHT": ("extend:<EnchantTypeArmRight>k__BackingField",),
}
ENCHANT_FIELDS["ARM_BOTH"] = ENCHANT_FIELDS["ARM_LEFT"] + ENCHANT_FIELDS["ARM_RIGHT"]
ENCHANT_ENUMS = {field: ENCHANT_TYPES for field in ENCHANT_FIELDS["ARM_BOTH"]}
ENCHANT_TYPE_EVIDENCE = dict(
    type="app.btable.Em0152_00BTableCommand.cCheckEnchantType",
    method="onExecute1457474",
    address="0x145e07fc0",
    end="0x145e08052",
)


def _enchant_type(argument):
    from ..shared.logic.values import scalar

    part = str(scalar(argument["_EditEnchantPartType"])).split("] ", 1)[-1]
    kind = str(scalar(argument["_EditEnchantType"])).split("] ", 1)[-1]
    if part not in ENCHANT_FIELDS or kind not in ENCHANT_TYPES:
        return None
    return dict(
        spec=(
            "all",
            *((field, "==", ENCHANT_TYPES[kind]) for field in ENCHANT_FIELDS[part]),
        ),
        extend=EXTEND,
        evidence=[ENCHANT_TYPE_EVIDENCE],
        summary=f"{part} 的 EnchantType 为 {kind}",
        enums=ENCHANT_ENUMS,
    )


FIELD_CHECKS = {
    "app.btable.Em0152_00BTableCommand.cCheckEnchantAny": dict(
        spec=(
            "any",
            (ENCHANT_FIELDS["ARM_LEFT"][0], "!=", -1),
            (ENCHANT_FIELDS["ARM_RIGHT"][0], "!=", -1),
        ),
        extend=EXTEND,
        evidence=[
            dict(
                type="app.btable.Em0152_00BTableCommand.cCheckEnchantAny",
                method="onExecute1457460",
                address="0x14a702670",
                end="0x14a7026c8",
            )
        ],
        summary="EnchantTypeArmLeft 或 EnchantTypeArmRight 不为 NONE",
        enums=ENCHANT_ENUMS,
    ),
    "app.btable.Em0152_00BTableCommand.cCheckEnchantType": _enchant_type,
}


def recover_condition(node, enemy_id, resources):
    """Reviewed field-comparison commands of this monster (FIELD_CHECKS)."""
    from ..shared.logic.field_checks import declared_condition

    return declared_condition(FIELD_CHECKS, node)


def verify_native_recipes(pe, metadata):
    """Verify both OBT field comparisons, their cast targets and enum meanings."""
    import hashlib

    expected = (
        (
            ENCHANT_TYPE_EVIDENCE,
            "746b3f59e25910f63d7da7c9ae7c278df69dc045ceba31207b5d8db51594d221",
        ),
        (
            FIELD_CHECKS["app.btable.Em0152_00BTableCommand.cCheckEnchantAny"][
                "evidence"
            ][0],
            "50bc3635a94f9d3706d2c59062bd8b0fb338887c93e5963286854dee3c0eb112",
        ),
    )
    for row, digest in expected:
        actual = metadata.get(name=row["type"])["methods"][row["method"]]
        start, end = int(row["address"], 16), int(row["end"], 16)
        if (
            int(actual["function"], 16) != start
            or hashlib.sha256(
                pe.read(
                    address=start,
                    size=end - start,
                )
            ).hexdigest()
            != digest
        ):
            raise ValueError("缠蛙附着状态比较指令变化：" + row["type"])
    for slot, owner in (
        (0x155DCB480, "app.cEnemyBTableCommandWork"),
        (0x155DC3E18, EXTEND),
    ):
        pointer = int.from_bytes(
            pe.read(
                address=slot,
                size=8,
            ),
            byteorder="little",
        )
        if pe.normalize(address=pointer) != int(
            metadata.get(name=owner)["address"], 16
        ):
            raise ValueError("缠蛙附着状态的运行时类型槽变化：" + owner)
    for key, offset in (
        ("EnchantTypeArmLeft", "0x15c"),
        ("EnchantTypeArmRight", "0x170"),
    ):
        field = metadata.fields(name=EXTEND)[f"<{key}>k__BackingField"]
        if (field["offset_from_base"], field["type"]) != (
            offset,
            "app.Em0152Def.ENCHANT_TYPE",
        ):
            raise ValueError("缠蛙手臂状态字段变化：" + key)
    for enum, values in (
        ("ENCHANT_TYPE", ENCHANT_TYPES),
        ("ENCHANT_PARTS", {"ARM_LEFT": 0, "ARM_RIGHT": 1, "ARM_BOTH": 2}),
    ):
        actual = metadata.enum(field_type="app.Em0152Def." + enum)[1]
        if any(
            actual.get(key) != (value & 0xFFFFFFFF) for key, value in values.items()
        ):
            raise ValueError("缠蛙附着状态枚举变化：" + enum)


def extract(context):
    """Select this monster's declared tables, imports and native method contexts."""
    return context.extract_enemy(
        enemy_id=ENEMY_ID,
        native_owner=NATIVE_OWNER,
    )


def build_model(
    exe,
    metadata,
    natives,
    native_index,
    helper_index,
    *,
    requests_path=None,
    inventory_path=None,
    context=None,
):
    """Extract this EM from its real slot/import closure and typed native calls."""
    from ..shared.models.native_recipe import build_monster

    return build_monster(
        enemy_id=ENEMY_ID,
        native_owner=NATIVE_OWNER,
        exe=exe,
        metadata=metadata,
        natives=natives,
        native_index=native_index,
        helper_index=helper_index,
        requests_path=requests_path,
        inventory_path=inventory_path,
        context=context,
    )
