"""HunterSkill_073 风压耐性: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_073"

OVER_LIMIT = {
    "levels": [],
    "note": "技能超限后，风压判定触发减伤时，接下来的 20 秒内受到的伤害减半。",
    "values": {},
    "evidence": "风压判定进入超限分支时，cHunterSkill.setSkillBadCondOverLimitBlessRate 设置减伤。getSkillBadCondOverLimitTime 取 PlayerSkillParam02._SkillBadCondOverlimitSkill073Time，cHunterStatus.applyDamage 在计时期间按 _SkillBadCondOverlimitBlessRate 乘算受伤值。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillResistWind_S": {
        "效果": "风压【小】影响倍率",
        "作用于": "风压【小】硬直的持续时间 _DurationRate",
        "计算": "设为该值（SkillData 槽 0 × 0.01）；为 0 时不受影响",
        "条件": "受到风压【小】时",
        "单位": "倍",
        "依据": "cDamageWindStartS.doEnter、cDamageWindStartSS.doEnter",
    },
    "getSkillResistWind_L": {
        "效果": "风压【大】影响倍率",
        "作用于": "风压【大】的硬直",
        "计算": "倍率（SkillData 槽 1 × 0.01）；为 0 时不受影响",
        "条件": "受到风压【大】时",
        "单位": "倍",
        "依据": "cHunterSkill.checkSkillWind",
    },
    "getSkillResistWind_Dragon": {
        "效果": "龙风压影响倍率",
        "作用于": "龙风压的硬直",
        "计算": "倍率（SkillData 槽 2 × 0.01）；为 0 时不受影响，为 1 时与无技能相同",
        "条件": "受到龙风压时",
        "单位": "倍",
        "依据": "cHunterSkill.checkSkillWind",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


# Functions using this skill that are recorded as links but not evaluated:
# (type, method, the evidence that they give the skill no shown value).
SKIPPED_FUNCTIONS = [
    (
        "app.cPorterStockDamage",
        "checkArmorSkill",
        f"{GAME_VERSION} 的 --all-links 对照覆盖 1 条链路、111 个等级与参数组合。与常规提取逐行对照，这些链路没有增加本技能可展示的效果。",
    ),
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID, SKIPPED_FUNCTIONS)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID, SKIPPED_FUNCTIONS)
