"""HunterSkill_063 力量解放: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_063"

OVER_LIMIT = {
    "levels": [6, 7],
    "note": "Lv.6、Lv.7 的基础持续时间分别为 135 秒、150 秒。",
    "values": {},
    "evidence": "cHunterSkill.beginSkillPowerAwake 在 Lv.6/7 取 PlayerSkillParam._PowerAwakeData[3,4] 作为时间基值，不计后续其他技能加成。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillPowerAwakeStaminaRate": {
        "效果": "耐力消耗倍率",
        "作用于": "耐力消耗",
        "计算": "乘算",
        "条件": "技能发动时（游戏说明）",
        "单位": "倍",
    },
    "getSkillPowerAwakeCriticalAdd": {
        "效果": "会心率加算",
        "作用于": "会心率",
        "计算": "加算（SkillData 槽 0），并入会心率汇总",
        "条件": "技能发动时（游戏说明）",
        "单位": "%",
        "依据": "cHunterSkill.getCalcCriticalAdd",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


# Functions using this skill that are recorded as links but not evaluated:
# (type, method, the evidence that they give the skill no shown value).
SKIPPED_FUNCTIONS = [
    (
        "app.cHunterHealth",
        "requestDamage",
        f"{GAME_VERSION} 的 --all-links 对照覆盖 2 条链路、640 个等级与参数组合。与常规提取逐行对照，这些链路没有增加本技能可展示的效果。",
    ),
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID, SKIPPED_FUNCTIONS)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID, SKIPPED_FUNCTIONS)
