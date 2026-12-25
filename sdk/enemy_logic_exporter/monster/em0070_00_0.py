"""Offline analysis entry for EM0070_00_0; no inferred or placeholder graph."""

ENEMY_ID = "EM0070_00_0"
NATIVE_OWNER = "Em0070_00"


def verify_native_recipes(pe, metadata):
    from ..shared.logic.command_effects import receipt, verify_command_effects

    proof = receipt(filename="em0070_rank.v1.json")
    verify_command_effects(
        pe=pe,
        metadata=metadata,
        proof=proof,
    )
    if metadata.fields(name="app.EnemyDef.ID")[ENEMY_ID]["default"] != 23:
        raise ValueError("影蜘蛛的 EnemyDef.ID 已变化")


def _selector_call(event):
    from ..shared.logic.command_effects import receipt
    from ..shared.native.bindings import pointer

    if event["arguments"][0] == pointer(owner="thread"):
        helpers = receipt(filename="em0070_rank.v1.json")["helpers"]
        # IsMainEnemy returns true immediately for unsigned EmID - 23 < 2.
        if (
            event["target"]
            == int(
                helpers["mainEnemy"]["address"],
                base=16,
            )
            and event["arguments"][1] == 23
        ):
            return True, 1
        if event["target"] == int(
            helpers["rank"]["address"],
            base=16,
        ):
            # Read-only CurrentRank. The MASTER comparison contributes to
            # candidate filtering, so its result must remain a runtime input.
            return True, None
    return False, None


def configure_selector(machine, enemy_id):
    from ..shared.native.bindings import pointer

    if enemy_id != ENEMY_ID or not machine.row["type"].startswith(
        "app.Em0070_00_BTable_"
    ):
        return
    machine.selector_fields = {
        ("operator", 0xC8, 8): pointer(owner="accessor"),
        ("accessor", 0x68, 8): pointer(owner="context_holder"),
        ("context_holder", 0x40, 8): pointer(owner="enemy_context"),
        ("enemy_context", 0x108, 8): pointer(owner="basic"),
        ("basic", 0x48, 4): 23,
    }
    machine.selector_call = _selector_call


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
