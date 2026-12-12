"""HunterSkill_119 裂伤耐性: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_119"

OVER_LIMIT = {
    "levels": [],
    "note": "技能超限后，裂伤判定触发减伤时，接下来的 20 秒内受到的伤害减半。",
    "values": {},
    "evidence": "裂伤判定进入超限分支时，cHunterSkill.setSkillBadCondOverLimitBlessRate 设置减伤。getSkillBadCondOverLimitTime 取 PlayerSkillParam02._SkillBadCondOverlimitSkill119Time，cHunterStatus.applyDamage 在计时期间按 _SkillBadCondOverlimitBlessRate 乘算受伤值。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillBleedResistanceDamageRate": {
        "效果": "裂伤伤害倍率",
        "作用于": "裂伤状态造成的伤害",
        "计算": "乘算；Lv3 不会陷入裂伤",
        "条件": "裂伤状态中（游戏说明）",
        "单位": "倍",
        "依据": "cHunterSkill.checkSkillBleed（按技能等级）",
    }
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID)
