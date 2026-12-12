"""HunterSkill_003 会心击【属性】: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_003"

OVER_LIMIT = {
    "levels": [4, 5],
    "note": "会心攻击的属性伤害倍率随武器种类提高，Lv.4 为 1.20 或 1.28 倍，Lv.5 为 1.25 或 1.35 倍。",
    "values": {
        "getSkillElementCriticalRate": [
            {
                "applies": "【单手剑、双刀、太刀、长枪、铳枪、斩击斧、盾斧、操虫棍、弓、轻弩】",
                "situation": "",
                "values": {"4": 1.2, "5": 1.25},
            },
            {
                "applies": "【大剑、大锤、狩猎笛、重弩】",
                "situation": "",
                "values": {"4": 1.28, "5": 1.35},
            },
        ]
    },
    "evidence": "cHunterSkill.getSkillElementCriticalRate 按武器读取 PlayerSkillParam._AttrPowerRateData，Lv.4/5 常规组取 [6,7]，大剑、大锤、狩猎笛、重弩取 [8,9]。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillElementCriticalRate": {
        "效果": "属性会心伤害倍率",
        "作用于": "会心攻击时的属性伤害",
        "计算": "乘算；按武器取不同数据",
        "条件": "会心攻击时（游戏说明）",
        "单位": "倍",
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
