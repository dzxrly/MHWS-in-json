"""HunterSkill_239 巨戟龙的默示录: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_239"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillChallengerAttrAttrAdd": {
        "效果": "属性值加算",
        "作用于": "属性值",
        "计算": "加算",
        "条件": "战斗中的大型怪物发怒时（游戏说明）",
        "单位": "点",
    },
    "calcElemFireRate：SkillData[HunterSkill_239]._value[0]": {
        "效果": "属性值倍率",
        "作用于": "属性值",
        "计算": "乘算",
        "条件": "战斗中的大型怪物发怒时（游戏说明）",
        "单位": "倍",
        "依据": "cHunterSkill.calcElemFireRate、calcElemWaterRate 与 calcElemDragonRate 的返回值均使用本技能的槽 0。",
    },
    "update→_HunterSkillParamInfo._ChallengerAttrLagTimer：_ChallengerAttr_MaxInTentLagTimer": {
        "效果": "发动延迟时间（InTent）",
        "作用于": "技能状态 _ChallengerAttrLagTimer",
        "计算": "设为该值",
        "条件": "逐帧更新中写入；字段名中的 InTent 含义未核实",
        "单位": "时间（游戏内部单位）",
        "依据": "cHunterSkill.update",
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
        f"{GAME_VERSION} 的 --all-links 对照覆盖 2 条链路、256 个等级与参数组合。与常规提取逐行对照，这些链路没有增加本技能可展示的效果。",
    ),
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID, SKIPPED_FUNCTIONS)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID, SKIPPED_FUNCTIONS)
