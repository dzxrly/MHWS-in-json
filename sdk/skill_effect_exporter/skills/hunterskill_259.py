"""HunterSkill_259: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_259"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = [
    f"{GAME_VERSION}：原生 getSkillCounterAttackReinforce_ActiveTime 读取 HunterSkill_260 的等级，经 SkillToGroupSkill 映射到本技能。等级为 2 时返回 PlayerSkillParam02._CounterAttackReinforce_MaxActiveTime_Lv1（30），为 4 时返回 _CounterAttackReinforce_MaxActiveTime_Lv2（35），其他等级返回 0。当前 SkillData 没有本技能的装备等级行。"
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(skill_id=SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(skill_id=SKILL_ID)
