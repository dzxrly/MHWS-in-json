"""HunterSkill_122 恶臭耐性: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_122"

OVER_LIMIT = {
    "levels": [],
    "note": "技能超限后，恶臭判定触发减伤时，接下来的 30 秒内受到的伤害减半。",
    "values": {},
    "evidence": "恶臭判定进入超限分支时，cHunterSkill.setSkillBadCondOverLimitBlessRate 设置减伤。getSkillBadCondOverLimitTime 取 PlayerSkillParam02._SkillBadCondOverlimitSkill122Time，cHunterStatus.applyDamage 在计时期间按 _SkillBadCondOverlimitBlessRate 乘算受伤值。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillBacteriaMasterMaxTimeRate": {
        "效果": "恶臭持续时间倍率",
        "作用于": "恶臭状态的持续时间（基础 50）",
        "计算": "乘算；为 0 时不会陷入",
        "条件": "陷入恶臭时",
        "单位": "倍",
        "依据": "cStench.onActivate",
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
