"""Base status parameters on weapon and ammo hit records."""

STATUS_MESSAGES = {
    "POISON": "MsgGUI060102_0003_00_00",
    "PARALYSE": "MsgGUI060102_0003_00_01",
    "SLEEP": "MsgGUI060102_0003_00_02",
    "BLAST": "MsgGUI060102_0003_00_03",
    "STAMINA": "MsgGUI060102_0003_00_04",
}


def status_types(*, enums):
    return {
        value: symbol for symbol, value in enums["app.HitDef.CONDITION_Fixed"].items()
    }


def fixed_status(*, values, types):
    condition = values["_AttackCond"]
    symbol = types.get(condition)
    if symbol == "NONE":
        return None
    if symbol not in STATUS_MESSAGES:
        raise ValueError(f"Unknown _AttackCond: {condition} ({symbol})")
    return {"type": symbol, "value": values["_CondValue"]}
