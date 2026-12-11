"""HunterSkill_295: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_295"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = [
    f"{GAME_VERSION}：getSkillHidingLostRate 传入 HunterSkill_163 并读取技能数值槽 0；原生映射将该编号关联到 HunterSkill_295。当前 SkillData 中没有 HunterSkill_295 的装备等级行。"
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(skill_id=SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(skill_id=SKILL_ID)
