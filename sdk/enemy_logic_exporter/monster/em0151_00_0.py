"""Offline analysis entry for EM0151_00_0; no inferred or placeholder graph."""

ENEMY_ID = "EM0151_00_0"
NATIVE_OWNER = "Em0151_00"

# checkCanDive543693, reviewed on 1.43.0.0.
DIVE_COMMAND = "app.btable.Em0151_00BTableCommand.cCheckCanDive"
DIVE_EXTEND = "app.cEm0151_00Extend"
DIVE_MATERIAL = 12

# Reviewed native methods; local histories are split only at their actual reads.
LOCAL_HISTORY_TABLES = {
    "app.Em0151_00_BTable_AttackStay_Export": (
        "table_99d48ac8_85b4_4b8f_a107_7da23c5f5889",
    ),
}


FORMULA_HISTORY_TABLES = {
    "app.Em0151_00_BTable_AttackStay_Export": (
        "table_99d48ac8_85b4_4b8f_a107_7da23c5f5889",
    )
}


def table_history_policy(row):
    method = row["method"]
    policy = {}
    local = LOCAL_HISTORY_TABLES.get(row["type"], ())
    if any(method.startswith(stem) and method[len(stem) :].isdigit() for stem in local):
        policy["local"] = True
    formula = FORMULA_HISTORY_TABLES.get(row["type"], ())
    if any(
        method.startswith(stem) and method[len(stem) :].isdigit() for stem in formula
    ):
        policy["formula"] = True
    return policy or None


def verify_native_recipes(pe, metadata):
    from ..shared.logic.dive_conditions import verify_dive

    return verify_dive(
        pe=pe,
        metadata=metadata,
        branch="effect",
        command=DIVE_COMMAND,
        extend=DIVE_EXTEND,
    )


def recover_condition(node, enemy_id, resources):
    if node.get("commandType") != DIVE_COMMAND or enemy_id != ENEMY_ID:
        return None
    from ..shared.logic.dive_conditions import dive_condition
    from ..shared.logic.expressions import combined, compare, runtime

    stage = "self_current_stage_no"
    area = "self_current_area_no"
    contact = "em0151_dive_ground_contact"
    material = "em0151_dive_ground_material_id"
    return dive_condition(
        branch="effect",
        expression=combined(
            "any",
            compare(
                key=stage,
                value=9,
                source="Area._CurrentStageNo",
            ),
            combined(
                "all",
                runtime(
                    key=contact,
                    source="castRayGroundEffect 返回的 cGroundInfo.Contact",
                ),
                compare(
                    key=material,
                    value=DIVE_MATERIAL,
                    source="castRayGroundEffect 返回的 MatInfo.Id",
                ),
                combined(
                    "any",
                    compare(
                        key=stage,
                        value=0,
                        operator="ne",
                        source="Area._CurrentStageNo",
                    ),
                    combined(
                        "all",
                        compare(
                            key=area,
                            value=11,
                            operator="ge",
                            source="Area._CurrentAreaNo",
                        ),
                        compare(
                            key=area,
                            value=15,
                            operator="le",
                            source="Area._CurrentAreaNo",
                        ),
                    ),
                ),
            ),
        ),
        inputs={
            contact: dict(
                label="潜地检测射线接触地面",
                boolean=True,
            ),
            material: dict(
                label="潜地检测射线命中的地面材质编号",
                number=True,
                min=0,
                max=0xFFFFFFFF,
            ),
        },
        summary="体素未阻止潜地时，地图 9 直接通过。其他地图须命中材质 12，地图 0 还限于区域 11 至 15",
        ray=dict(
            query="EnemyUtil.castRayGroundEffect(Character, null, 5, 1, false)",
            positionSource="未传入位置。_GroundInfoPrev.Contact 为真时取其 Pos，否则取角色的 Transform.Position",
            resultFields=dict(
                contact=contact,
                materialId=material,
            ),
            materialSource="cGroundInfo.MatInfo.Id",
        ),
    )


def extract(context):
    """Select this monster's declared tables, imports and native method contexts."""
    return context.extract_enemy(ENEMY_ID, NATIVE_OWNER)


def build_model(
    exe,
    metadata,
    natives,
    native_index,
    helper_index,
    *,
    requests_path=None,
    inventory_path=None,
    context=None
):
    """Extract this EM from its real slot/import closure and typed native calls."""
    from ..shared.models.native_recipe import build_monster

    return build_monster(
        ENEMY_ID,
        NATIVE_OWNER,
        exe,
        metadata,
        natives,
        native_index,
        helper_index,
        requests_path=requests_path,
        inventory_path=inventory_path,
        context=context,
    )
