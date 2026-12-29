"""Monster-specific meat selection, from the corresponding cEm*Extend methods.

Only a part's referenced slots can be used. A fourth field in the selection
points to the same part and state of an individual without a quest override.
"""

from src.database.missions.build import _enum_symbol
from src.database.missions.difficulty import ZERO_GUID

# Its ConstraintData exceeds the repository file size limit. The six
# LegendaryScar part/meat pairs match these regular wound GUIDs exactly.
GUARDIAN_FULGUR_SCARS = ("HEAD", "NECK", "RIGHT_LEG", "TORSO", "LEFT_LEG", "TAIL")


def _value(wrapped: dict):
    return next(iter(wrapped.values()))


def _meat(reference: dict) -> str:
    return reference["app.cEmParamGuid_Meats"]["Value"]


def adjustment(enemy: str, role: str, state: str) -> str | None:
    if enemy == "EM0070_00_0" and role == "ROLE_COLLAB_01":
        return "clone"
    if state == "KING" and enemy in {"EM0157_00_0", "EM0160_00_0", "EM0162_00_0"}:
        return "king"
    return None


def scar_conversions(enemy: str, unique: dict, hard: bool | None) -> dict[str, str]:
    # setupMeatSettingKing (Uth Duna) / onBossZakoExtendSetup (Arkveld).
    if enemy == "EM0157_00_0":
        key = "_LegendaryParam_Hard_King" if hard else "_LegendaryParam_King"
        source = _value(wrapped=unique[key])
    elif enemy == "EM0160_00_0":
        source = unique
    else:
        return {}
    conversions = {}
    for wrapped in source["_ScarMeatConvert"]:
        pair = _value(wrapped=wrapped)
        conversions[_meat(reference=pair["_Before"])] = _meat(reference=pair["_After"])
    return conversions


def barrier_slots(unique: dict) -> dict[str, str]:
    # changeBarrierModeMeats / tryGetMeat: level zero is shared. In each
    # mode levels 1 and 2 refer to the same slot in the current table.
    result = {}
    for wrapped in _value(wrapped=unique["_BarrierModeMeats"])["Meats"]:
        record = _value(wrapped=wrapped)
        mode = _enum_symbol(value=record["Mode"])
        base, first, second = [_enum_symbol(value=m) for m in record["Meats"]]
        if base != "NORMAL" or first != second:
            raise ValueError(f"Unexpected barrier levels for {mode}: {record['Meats']}")
        result[{"FLAME": "flame", "BLAST": "blast"}[mode]] = first.title()
    return result


def arm_slots(unique: dict, stage: str) -> dict[str, str]:
    # getArmEnchantDataID defaults to NORMAL outside the listed areas.
    # AI_INTERRUPT_ID.UNIQUE can also force FULGURITE independent of area.
    types = {
        _enum_symbol(value=row["EnchantID"])
        for entry in unique["_ArmEnchantDataList"]
        if _enum_symbol(value=(row := _value(wrapped=entry))["_StageID"]) == stage
    }
    result = {
        "coated": "Custom2",
        "fulgurite" if "FULGURITE" in types else "forcedFulgurite": "Custom1",
    }
    if "SOIL" in types:
        result["soil"] = "Custom3"
    return result


def heat_meats(unique: dict) -> tuple[dict, str]:
    common = _value(wrapped=_value(wrapped=unique["_Info"])["Common"])
    heat = _value(wrapped=common["HeatInfo"])
    by_part = {}
    for wrapped in _value(wrapped=heat["_HeatPartsTable"])["_ParamList"]:
        rule = _value(wrapped=wrapped)
        for part in rule["_PartsGuidArray"]:
            by_part[part["app.cEmParamGuid_Parts"]["Value"]] = {
                state: _meat(reference=rule[f"_{state.title()}ScarMeat"])
                for state in ("solid", "liquid", "gas")
            }
    return by_part, _meat(reference=common["GeyserScarMeat"])


def part_states(*, enemy: str, part: dict, index: int, note: str | None, slots: dict):
    """Yield kind, state label, effective meat GUID and comparable default GUID."""
    normal = part["_MeatGuidNormal"]
    broken = part["_MeatGuidBreak"]
    custom = part["_MeatGuidCustom1"]
    has_custom = custom != ZERO_GUID
    if enemy == "EM0070_00_0":
        # updateMeat checks full break of _MultiPartsArray[2] for all parts.
        if note == "clone":
            yield "part", "mantle", custom, normal
            yield "break", "mantleBroken", part["_MeatGuidCustom2"], broken
        else:
            yield "part", "mantle", normal, None
            yield "break", "mantleBroken", broken, None
        return

    if note == "king":
        # setupMeatSettingKing / setupMeat / doStartBegin, respectively.
        if has_custom and (
            enemy == "EM0157_00_0"
            or (enemy == "EM0162_00_0" and 2 <= index <= 6)
            or (enemy == "EM0160_00_0" and index == 0)
        ):
            yield "part", "normal", custom, normal
            return
        if enemy == "EM0160_00_0" and index in (7, 8):
            # onChangeGallianNumStateDetail: side follows GALIAN_NUM_STATE.
            charged = part["_MeatGuidCustom2"]
            yield "part", "two", custom, normal
            yield "state", "threeRight", charged if index == 8 else custom, normal
            yield "state", "threeLeft", charged if index == 7 else custom, normal
            yield "state", "four", charged, normal
            return

    # onCondition_Activate/End and changeMeatOnConditionChanged.
    if enemy == "EM0100_51_0" and has_custom:
        yield "part", "normal", custom, None
        if broken != ZERO_GUID:
            yield "break", "poweredBroken", part["_MeatGuidCustom2"], None
        yield "state", "depleted", normal, None
        if broken != ZERO_GUID:
            yield "break", "depletedBroken", broken, None
        return

    base = "normal"
    if has_custom:
        base = {
            "EM0027_00_0": "noBarrier",
            "EM0078_00_0": "solid",
            "EM0152_00_0": "bare",
            "EM0155_00_0": "inflated",
            "EM0158_00_0": "unwrapped",
        }.get(enemy, base)
    yield "part", base, normal, None
    if broken != ZERO_GUID:
        yield "break", "broken", broken, None

    if enemy == "EM0078_00_0":
        if has_custom:
            yield "state", "liquid", custom, None
            yield "state", "gas", part["_MeatGuidCustom2"], None
        # startGeyserChance overrides all parts, including hidden ones.
        yield "state", "geyser", part["_MeatGuidCustom3"], None
        if part["_MeatGuidCustom4"] != ZERO_GUID:
            yield "state", "downhill", part["_MeatGuidCustom4"], None
    elif has_custom:
        if slots:
            for state, slot in slots.items():
                yield "state", state, part["_MeatGuid" + slot], None
        elif enemy == "EM0071_00_0":  # changeMeatStateSuper
            yield "state", "frenzy", custom, None
        elif enemy == "EM0082_00_0":
            # updateMeat: only after the respective claw breaks.
            state = "tengenBroken" if broken != ZERO_GUID else "tengen"
            yield "state", state, custom, None
        elif enemy == "EM0155_00_0":  # startGasExpandSelect / startGasDeflateSelect
            yield "state", "deflated", custom, None
        elif enemy == "EM0158_00_0":  # changeWrapBody / changeWrapTentacle
            yield "state", "oil", custom, None
            yield "state", "burning", part["_MeatGuidCustom2"], None
        elif enemy == "EM0159_00_0":  # changeBlazingMode
            yield "state", "blazing", custom, None
        elif enemy == "EM0164_50_0":
            if index in (4, 5, 7, 8):  # changeEnergyCondition
                yield "state", "wingDepleted", custom, None
            elif 9 <= index <= 15:  # onChangeLastPhase
                yield "state", "final", custom, None
        elif enemy == "EM0166_00_0":  # onSpAtkMissed, independent of quest form
            yield "state", "missed", custom, None
