"""Offline analysis entry for EM0070_00_0; no inferred or placeholder graph."""

ENEMY_ID = "EM0070_00_0"
NATIVE_OWNER = "Em0070_00"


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
    context=None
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
