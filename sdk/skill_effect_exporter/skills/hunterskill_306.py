"""HunterSkill_306: extraction steps, meanings of its shown effect values, notes."""

from ..config import HUNTER_SKILL
from ..shared.native.values import f32_bits

SKILL_ID = "HunterSkill_306"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    # A unit input exposes the native multiplier for each weapon.
    return context.extract_skill(
        skill_id=SKILL_ID,
        argument_values={
            (HUNTER_SKILL, "getSkillAttrConvertDragon_AddElem"): {
                0: [("arg1=1", f32_bits(value=1.0))]
            }
        },
    )


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(skill_id=SKILL_ID)
