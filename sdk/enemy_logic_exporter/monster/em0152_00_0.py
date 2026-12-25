"""Offline analysis entry for EM0152_00_0; no inferred or placeholder graph."""

from ..shared.logic.command_effects import receipt, verify_command_effects
from ..shared.native.evidence import evidence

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
ENCHANT_ANY = "app.btable.Em0152_00BTableCommand.cCheckEnchantAny"
ENCHANT_TYPE = "app.btable.Em0152_00BTableCommand.cCheckEnchantType"
PROOF = receipt(filename="em0152_enchant.v1.json")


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
        evidence=[evidence(row=PROOF["commands"][ENCHANT_TYPE])],
        summary=f"{part} 的 EnchantType 为 {kind}",
        enums=ENCHANT_ENUMS,
    )


FIELD_CHECKS = {
    ENCHANT_ANY: dict(
        spec=(
            "any",
            (ENCHANT_FIELDS["ARM_LEFT"][0], "!=", -1),
            (ENCHANT_FIELDS["ARM_RIGHT"][0], "!=", -1),
        ),
        extend=EXTEND,
        evidence=[evidence(row=PROOF["commands"][ENCHANT_ANY])],
        summary="EnchantTypeArmLeft 或 EnchantTypeArmRight 不为 NONE",
        enums=ENCHANT_ENUMS,
    ),
    ENCHANT_TYPE: _enchant_type,
}


def recover_condition(node, enemy_id, resources):
    """Reviewed field-comparison commands of this monster (FIELD_CHECKS)."""
    from ..shared.logic.field_checks import declared_condition

    return declared_condition(FIELD_CHECKS, node)


def verify_native_recipes(pe, metadata):
    """Verify both OBT field comparisons, their cast targets and enum meanings."""
    verify_command_effects(
        pe=pe,
        metadata=metadata,
        proof=PROOF,
    )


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
