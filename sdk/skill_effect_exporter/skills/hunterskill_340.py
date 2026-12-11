"""HunterSkill_340: extraction steps, meanings of its shown effect values, notes."""

from ..config import HUNTER_SKILL

SKILL_ID = "HunterSkill_340"


def charge_indices(*, level):
    # getIcedWeaponAttackRate chooses the Lv1 pack at equipped levels 2/3
    # and the Lv2 pack at 4/5, then indexes it with cIcedWeaponInfo._IcedWeapon_Level.
    # The OBT packs have four and five entries respectively.
    return range({2: 4, 3: 4, 4: 5, 5: 5}.get(level, 0))


STATE_DIMENSIONS = {
    (HUNTER_SKILL, "getIcedWeaponAttackRate"): {
        "name": "_IcedWeapon_Level",
        "field": ("app.cHunterSkillParamInfo.cIcedWeaponInfo", "_IcedWeapon_Level"),
        "indices": charge_indices,
    }
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(skill_id=SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(skill_id=SKILL_ID)
