"""HunterSkill_176 煌雷龙之力: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_176"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillElecStorageTimeAdd": {
        "效果": "力量解放持续时间加算",
        "作用于": "“力量解放”的持续时间",
        "计算": "加算",
        "条件": "调用处未追踪到",
        "单位": "时间（游戏内部单位）",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID)
